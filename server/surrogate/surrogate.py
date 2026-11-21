import hashlib
import os
import socket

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

MAX_BYTES = int(os.environ.get("CACHE_MAX_BYTES", CACHE_MAX_BYTES))

cache = {}  # clé -> (status, content-type, corps)
cache_size = 0
import json


def update_cache_view():
    data = {
        "cache_size": cache_size,
        "max_bytes": MAX_BYTES,
        "images": [
            {"key": key, "size": len(value[2])}
            for key, value in cache.items()
        ]
    }

    with open(CACHE_VIEW_FILE, "w") as f:
        json.dump(data, f, indent=2)

def cache_put(key, status, ctype, body):
    global cache_size
    size = len(body)

    # Objet plus gros que tout le cache : on ne le stocke pas
    if size > MAX_BYTES:
        # print(f"[surrogate.py - {NAME}] cache_put: {key} ignoré (taille trop grande: {size} > {MAX_BYTES})")
        return

    # Si la clé existe déjà (deux MISS simultanés), on retire l'ancienne version
    old = cache.pop(key, None)
    if old:
        cache_size -= len(old[2])

    # LRU : on évince les plus anciennes entrées jusqu'à avoir assez de place
    while cache and cache_size + size > MAX_BYTES:
        oldest = next(iter(cache))
        cache_size -= len(cache.pop(oldest)[2])
        # print(f"[surrogate.py - {NAME}] éviction LRU de {oldest}", flush=True)

    cache[key] = (status, ctype, body)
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
            "X-Owner": owner or "-",
            "X-Cluster": CLUSTER,
        },
    )
    # print(f"[{NAME}] reply() -> status={status}, ctype={ctype}, xcache={xcache}, owner={owner}")
    # print(f"[{NAME}] response headers = {dict(resp.headers)}")
    return resp


async def serve_local(key, hit_label, miss_label, owner=None):
    entry = cache.get(key)
    if entry:
        cache[key] = cache.pop(key)  # LRU : on remet l'entrée en fin de dict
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
    global cache_size
    key = "/" + full_path
    old = cache.pop(key, None)
    if old:
        cache_size -= len(old[2])
    print(f"[surrogate.py] - DELETE /purge/{full_path:path} from origin")
    return {"purged": key, "surrogate": NAME, "found": old is not None}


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
        f"[{NAME}] :{HTTP_PORT} origin={URL_ORIGIN} cache={MAX_BYTES}o membres={URL_PEERS}",
        flush=True,
    )
    uvicorn.run(app, host="::", port=HTTP_PORT)
