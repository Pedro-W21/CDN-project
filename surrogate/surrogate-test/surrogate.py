import os, time, hashlib
import httpx
from fastapi import FastAPI, Request, Response

ORIGIN = os.environ.get("ORIGIN", "http://192.168.3.2:8080").rstrip("/")
MAX_BYTES = int(os.environ.get("CACHE_MAX_BYTES", str(5 * 1024 * 1024)))
PORT   = int(os.environ.get("PORT", "8080"))
NAME   = os.environ.get("NAME", os.uname().nodename)

SELF  = os.environ.get("SELF_URL", "").rstrip("/")
PEERS = [p.strip().rstrip("/") for p in os.environ.get("PEERS", "").split(",") if p.strip()]
if SELF and SELF not in PEERS:
    PEERS.append(SELF)

cache = {}  # clé -> (status, content-type, corps)
cache_size = 0

def cache_put(key, status, ctype, body):
    global cache_size
    size = len(body)

    # Objet plus gros que tout le cache : on ne le stocke pas
    if size > MAX_BYTES:
        return

    # Si la clé existe déjà (deux MISS simultanés), on retire l'ancienne version
    old = cache.pop(key, None)
    if old:
        cache_size -= len(old[2])

    # LRU : on évince les plus anciennes entrées jusqu'à avoir assez de place
    while cache and cache_size + size > MAX_BYTES:
        oldest = next(iter(cache))
        cache_size -= len(cache.pop(oldest)[2])
        print(f"[{NAME}] éviction LRU de {oldest}", flush=True)

    cache[key] = (status, ctype, body)
    cache_size += size

app = FastAPI()
client = httpx.AsyncClient(timeout=httpx.Timeout(5.0, connect=2.0), follow_redirects=False)


def owner_of(key: str) -> str:
    """Rendezvous hashing : le membre au meilleur score est le propriétaire."""
    return max(PEERS, key=lambda p: hashlib.sha256((p + key).encode()).digest())


async def fetch(url: str, internal: bool = False):
    """GET url -> (statut, content-type, corps, x-cache). Lève une exception si injoignable."""
    headers = {"X-Internal": "1"} if internal else {}
    r = await client.get(url, headers=headers)   # httpx ne lève pas sur 4xx/5xx
    return (r.status_code,
            r.headers.get("content-type", "application/octet-stream"),
            r.content,
            r.headers.get("x-cache", ""))


def reply(status, ctype, body, xcache, owner):
    return Response(
        content=body,
        status_code=status,
        media_type=ctype,
        headers={
            "X-Cache": xcache,
            "X-Surrogate": NAME,
            "X-Owner": owner or "-",
        },
    )


async def serve_local(key, hit_label, miss_label, owner=None):
    entry = cache.get(key)
    if entry:
        cache[key] = cache.pop(key)   # LRU : on remet l'entrée en fin de dict
        return reply(entry[0], entry[1], entry[2], hit_label, owner or SELF)

    try:
        status, ctype, body, _ = await fetch(ORIGIN + key)
    except Exception as e:
        return reply(502, "text/plain", f"Origin unreachable: {e}\n".encode(),
                     "ERROR", owner or SELF)

    if status == 200:
        cache_put(key, status, ctype, body)
    return reply(status, ctype, body, miss_label, owner or SELF)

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
    if internal or not PEERS:
        return await serve_local(key, "HIT", "MISS")

    owner = owner_of(key)
    if owner == SELF:
        return await serve_local(key, "HIT", "MISS")

    # Pas propriétaire : on demande au propriétaire
    try:
        status, ctype, body, xc = await fetch(owner + key, internal=True)
        return reply(status, ctype, body, "PEER-" + (xc or "UNKNOWN"), owner)
    except Exception as e:
        print(f"[{NAME}] pair {owner} injoignable ({e}), repli sur l'origin", flush=True)
        return await serve_local(key, "HIT", "FALLBACK", owner)


if __name__ == "__main__":
    import uvicorn
    print(f"[{NAME}] :{PORT} origin={ORIGIN} cache={MAX_BYTES}o membres={PEERS}", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=PORT)