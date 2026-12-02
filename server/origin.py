import asyncio
import os
from time import sleep, time_ns

from pathlib import Path

import httpx
from config import (
    HTTP_PORT,
    IMAGES_DIR,
    IP_ORIGIN_SERVER,
    IP_SURROGATES,
    STARTUP_TIMER,
    image_path,
    node_url,
)
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse

app = FastAPI()

# Client used to purge the surrogates. Bound to the origin's own address so the
# replies come back here, with short timeouts so a dead surrogate doesn't block the producer.
purge_client = httpx.AsyncClient(
    timeout=httpx.Timeout(2.0, connect=1.0),
    trust_env=False,
    transport=httpx.AsyncHTTPTransport(local_address=str(IP_ORIGIN_SERVER)),
)


async def purge_one(ip, name: str):
    url = f"{node_url(ip)}/purge/image/{name}"
    try:
        r = await purge_client.delete(url)
        found = r.json().get("found") if r.status_code == 200 else None
        print(f"[origin.py] - DELETE /purge/image/{name} to surrogate {ip} (found={found})", flush=True)
    except (httpx.HTTPError, ValueError) as e:
        print(f"[origin.py] - DELETE /purge/image/{name} to surrogate {ip} FAILED: {e!r}", flush=True)


async def purge_surrogates(name: str):
    """Tell every surrogate (unique addresses, not anycast) to drop its cached copy, in parallel."""
    await asyncio.gather(*(purge_one(ip, name) for ip in IP_SURROGATES))


def get_real_name(name: str) -> str:
    path = IMAGES_DIR / name

    if not path.is_file():
        return f"{path.stem}-{time_ns()}{path.suffix}"

    return name


@app.get("/image")
def list_images():
    print("[origin.py] - GET /image to consumer")
    return sorted(p.name for p in IMAGES_DIR.glob("*.jpg") if p.name != "404.jpg")


@app.get("/image/{name}")
def get_image(name: str):
    """Called by a surrogate on a cache miss: the image is only sent on request."""
    path = image_path(name)
    if not path.is_file():
        return FileResponse(
            IMAGES_DIR / "404.jpg", media_type="image/jpeg", status_code=404
        )
    print(f"[origin.py] - GET /image/{name} to surrogate")
    return FileResponse(path, media_type="image/jpeg")


@app.post("/image/{name}", status_code=201)
async def upload_image(name: str, file: UploadFile):
    """Called by the producer: store the image. Surrogates fetch it later with a GET."""
    if file.content_type != "image/jpeg":
        raise HTTPException(status_code=415, detail="only image/jpeg is supported")

    real_name = get_real_name(name)
    is_update = real_name == name   # the name already exists: new version of an existing image

    content = await file.read()
    path = image_path(real_name)
    path.write_bytes(content)       # overwrites the old version if there was one

    print(f"[origin.py] - POST /image/{real_name} from producer")

    # Purge AFTER writing: a surrogate that misses right after the purge gets the new version
    if is_update:
        await purge_surrogates(real_name)
    return {"image": real_name}


@app.delete("/image/{name}")
async def delete_image(name: str):
    """Called by the producer: remove the image from the origin."""
    path = Path(IMAGES_DIR / name)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="image not found")

    path.unlink()

    print(f"[origin.py] - DELETE /image/{name} from producer")
    await purge_surrogates(name)
    return {"image": name}


if __name__ == "__main__":
    import uvicorn

    sleep(STARTUP_TIMER)

    print(
        f"{HTTP_PORT} origin={IP_ORIGIN_SERVER} surrogates={IP_SURROGATES}",
        flush=True,
    )
    uvicorn.run(app, host="::", port=HTTP_PORT)
