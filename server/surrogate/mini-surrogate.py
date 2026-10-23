import hashlib
import socket

import httpx
from fastapi import FastAPI, Request, Response

from config import HTTP_PORT, URL_ORIGIN, get_members, node_url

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

cache = {}  # clé -> valeure


def cache_put(key, body):
    cache[key] = body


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
    """GET url -> (st    timeout=httpx.Timeout(5.0, connect=2.0),atut, content-type, corps, x-cache). Lève une exception si injoignable."""
    # envoie un X-Internal et récupère un X-Cache`
    headers = {"X-Internal": "1"} if internal else {}
    r = await client.get(url, headers=headers)  # httpx ne lève pas sur 4xx/5xx
    return (
        r.status_code,
        r.content,
        r.headers.get("x-cache", ""),
    )


def reply(status, ctype, body, xcache, owner):
    return Response(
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


async def serve_local(key, hit_label, miss_label, owner=None):
    entry = cache.get(key)
    if entry:
        cache[key] = cache.pop(key)  # LRU : on remet l'entrée en fin de dict
        return reply(entry[0], entry[1], entry[2], hit_label, owner or URL_SELF)

    try:
        status, ctype, body, _ = await fetch(URL_ORIGIN + key)
    except Exception as e:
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
    return {"purged": key, "surrogate": NAME, "found": old is not None}


@app.get("/{full_path:path}")
async def handle(request: Request, full_path: str):
    # clé = chemin + query string (équivalent de self.path)
    key = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    internal = request.headers.get("X-Internal") == "1"

    # Requête d'un pair : jamais de re-relais (évite les boucles)
    if internal or not URL_PEERS:
        return await serve_local(key, "HIT", "MISS")

    owner = owner_of(key)
    if owner == URL_SELF:
        return await serve_local(key, "HIT", "MISS")

    # Pas propriétaire : on demande au propriétaire
    try:
        status, ctype, body, xc = await fetch(owner + key, internal=True)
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
