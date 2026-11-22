import hashlib
import os
import socket
import shutil
from collections import OrderedDict
from pathlib import Path

import httpx
from fastapi import FastAPI, Request, Response

from config import (
    CACHE_MAX_BYTES,
    CACHE_VIEW_FILE,
    HTTP_PORT,
    URL_ORIGIN,
    get_members,
    node_url,
)

NAME = socket.gethostname()  # "s1", "s4"...
"""
MEMBERS = [ 
    "C1-S1": ipaddress.IPv6Address("2001:db8:1::2"),
    "C1-S2": ipaddress.IPv6Address("2001:db8:1::3"),
    "C1-S3": ipaddress.IPv6Address("2001:db8:1::4"),
    "C1-S4": ipaddress.IPv6Address("2001:db8:1::5"),
]
"""
CLUSTER, MEMBERS = get_members(NAME)
URL_PEERS = [node_url(ip) for ip in MEMBERS.values()]  # seulement MON cluster
URL_SELF = node_url(MEMBERS[NAME])
PEER_NAMES = {node_url(ip): name for name, ip in MEMBERS.items()}

MAX_BYTES = int(os.environ.get("CACHE_MAX_BYTES", CACHE_MAX_BYTES))

CACHE_DIR = Path(os.environ.get("CACHE_DIR", f"/tmp/cache-{NAME}"))
shutil.rmtree(CACHE_DIR, ignore_errors=True)   # cache vide à chaque démarrage
CACHE_DIR.mkdir(parents=True)

index = OrderedDict()   # clé -> (status, content-type, taille), du moins récent au plus récent
cache_size = 0
import json

def dump_cache():
    items = ", ".join(f"{k} ({m[2]}o)" for k, m in index.items())
    print(f"[{NAME}] cache {cache_size}/{MAX_BYTES}o : [{items}]", flush=True)

def body_path(key):
    return CACHE_DIR / hashlib.sha256(key.encode()).hexdigest()


def cache_drop(key):
    """Supprime une entrée (index + fichier). Renvoie True si elle existait."""
    global cache_size
    meta = index.pop(key, None)
    if meta is None:
        return False
    cache_size -= meta[2]
    body_path(key).unlink(missing_ok=True)
    return True


def cache_get(key):
    """Renvoie (status, ctype, body) ou None, et marque l'entrée comme récente (LRU)."""
    meta = index.get(key)
    if meta is None:
        return None
    try:
        body = body_path(key).read_bytes()
    except FileNotFoundError:        # fichier disparu : on oublie l'entrée
        cache_drop(key)
        return None
    index.move_to_end(key)
    return meta[0], meta[1], body


def update_cache_view():
    data = {
        "cache_size": cache_size,
        "max_bytes": MAX_BYTES,
        "images": [
            {"key": key, "size": meta[2]}
            for key, meta in index.items()
        ]
    }

    with open(CACHE_VIEW_FILE, "w") as f:
        json.dump(data, f, indent=2)

def cache_put(key, status, ctype, body):
    global cache_size
    size = len(body)
    if size > MAX_BYTES:
        # print(f"[surrogate.py - {NAME}] cache_put: {key} ignoré (taille trop grande: {size} > {MAX_BYTES})")
        return

    cache_drop(key)                  # remplace l'ancienne version si elle existe
    while index and cache_size + size > MAX_BYTES:   # LRU : on évince les plus anciennes
        oldest = next(iter(index))
        cache_drop(oldest)
        print(f"[{NAME}] éviction LRU de {oldest}", flush=True)

    path = body_path(key)
    tmp = path.with_suffix(".tmp")   # écriture puis renommage : jamais de fichier à moitié écrit
    tmp.write_bytes(body)
    tmp.replace(path)
    index[key] = (status, ctype, size)
    cache_size += size

    update_cache_view()

    # print(f"[surrogate.py - {NAME}] cache updated: key={key}, size={cache_size}")
    # print(f"[surrogate.py - {NAME}] cache keys = {list(cache.keys())}")

app = FastAPI()

transport = httpx.AsyncHTTPTransport(local_address=str(MEMBERS[NAME]))
client = httpx.AsyncClient(
    timeout=httpx.Timeout(5.0, connect=2.0),
    follow_redirects=False,
    trust_env=False,
    transport=transport,
)


def owner_of(key: str) -> str:
    """Rendezvous hashing : le membre au meilleur score est le propriétaire."""
    return max(URL_PEERS, key=lambda p: hashlib.sha256((p + key).encode()).digest())


def owner_name(owner):
    return PEER_NAMES.get(owner, owner or "-")


async def fetch(url: str, internal: bool = False):
    """GET url -> (statut, content-type, corps, x-cache). Lève une exception si injoignable."""
    headers = {"X-Internal": "1"} if internal else {}
    r = await client.get(url, headers=headers)  # httpx ne lève pas sur 4xx/5xx
    return (
        r.status_code,
        r.headers.get("content-type", "application/octet-stream"),
        r.content,
        r.headers.get("x-cache", ""),
    )


def reply(status, ctype, body, xcache, owner):
    resp = Response(
        content=body,
        status_code=status,
        media_type=ctype,
        headers={
            "X-Cache": xcache,
            "X-Surrogate": NAME,
            "X-Owner": owner_name(owner),
            "X-Cluster": CLUSTER,
        },
    )
    # print(f"[{NAME}] reply() -> status={status}, ctype={ctype}, xcache={xcache}, owner={owner}")
    # print(f"[{NAME}] response headers = {dict(resp.headers)}")
    return resp


async def serve_local(key, hit_label, miss_label, owner=None):
    entry = cache_get(key)
    if entry:  # cache_get a déjà remis l'entrée en fin d'index (LRU)
        # print(f"[{NAME}] CACHE HIT pour {key} => label={hit_label}")
        return reply(entry[0], entry[1], entry[2], hit_label, owner or URL_SELF)

    # print(f"[{NAME}] CACHE MISS pour {key} => label={miss_label}")
    try:
        status, ctype, body, _ = await fetch(URL_ORIGIN + key)
    except Exception as e:
        print(f"[{NAME}] ERROR origin unreachable: {e}")
        return reply(
            502,
            "text/plain",
            f"Origin unreachable: {e}\n".encode(),
            "ERROR",
            owner or URL_SELF,
        )

    if status == 200:
        cache_put(key, status, ctype, body)
    return reply(status, ctype, body, miss_label, owner or URL_SELF)


@app.delete("/purge/{full_path:path}")
async def purge(full_path: str):
    key = "/" + full_path
    found = cache_drop(key)
    if found:
        update_cache_view()
    print(
        f"[surrogate.py] - DELETE {key} from origin "
        f"({'removed from cache' if found else 'not in cache'})",
        flush=True,
    )
    return {"purged": key, "surrogate": NAME, "found": found}


@app.get("/{full_path:path}")
async def handle(request: Request, full_path: str):
    # clé = chemin + query string (équivalent de self.path)
    key = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    internal = request.headers.get("X-Internal") == "1"

    # Requête d'un pair : jamais de re-relais (évite les boucles)
    if internal:
        print(f"[surrogate.py] - GET /{full_path} to surrogate")
        return await serve_local(key, "HIT", "MISS")
    if not URL_PEERS:
        print(f"[surrogate.py] - GET /{full_path} to consumer")
        return await serve_local(key, "HIT", "MISS")

    owner = owner_of(key)
    if owner == URL_SELF:
        print(f"[surrogate.py] - GET /{full_path} to consumer")
        return await serve_local(key, "HIT", "MISS")

    # Pas propriétaire : on demande au propriétaire
    try:
        print(f"[surrogate.py] GET {key} from consumer")
        status, ctype, body, xc = await fetch(owner + key, internal=True)
        print(f"[surrogate.py] RESPONSE {key} to consumer")
        return reply(status, ctype, body, "PEER-" + (xc or "UNKNOWN"), owner)
    except Exception as e:
        print(
            f"[{NAME}] pair {owner} injoignable ({e}), repli sur l'origin", flush=True
        )
        return await serve_local(key, "HIT", "FALLBACK", owner)


if __name__ == "__main__":
    import uvicorn

    print(
        f"[{NAME}] :{HTTP_PORT} origin={URL_ORIGIN} surrogates={URL_PEERS} cache={MAX_BYTES}o",
        flush=True,
    )
    uvicorn.run(app, host="::", port=HTTP_PORT)
