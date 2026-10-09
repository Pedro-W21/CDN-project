# Run with:  uv run uvicorn origin_server:app --host :: --port 8000

import asyncio
import re
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse

from config import IP_SURROGATES, node_url

IMAGES_DIR = Path(__file__).parent / "images"
PUSH_TIMEOUT = 5.0

# Only simple names, so "../../etc/passwd" can't escape IMAGES_DIR
VALID_NAME = re.compile(r"^[A-Za-z0-9_-]+$")

app = FastAPI()


def image_path(name: str) -> Path:
    if not VALID_NAME.match(name):
        raise HTTPException(status_code=400, detail="invalid image name")
    return IMAGES_DIR / f"{name}.jpg"


async def push_to_surrogates(
    method: str, name: str, content: bytes | None = None
) -> dict[str, str]:
    """Replay a POST/DELETE on every surrogate in parallel.

    A failing surrogate doesn't fail the whole request: the origin keeps the
    image and returns the status of each surrogate so the producer knows.

    push_to_surrogates(name):
        for surrogate in surrogates:
            url = surrogate_IP/image/name
            if send:
                post client.post(url, {"file": (name, content, "image/jpeg"))
            else:
                client.delete(url)
            results[surrogate_IP]="ok" OR results[surrogate_IP]="error: err"
        return results
    """

    async def push(client: httpx.AsyncClient, ip) -> tuple[str, str]:
        url = f"{node_url(ip)}/image/{name}"
        try:
            if method == "POST":
                if content:
                    files = {"file": (f"{name}.jpg", content, "image/jpeg")}
                    resp = await client.post(url, files=files)
                else:
                    ...
            else:
                resp = await client.delete(url)
            resp.raise_for_status()
            # if no errors
            return str(ip), "ok"

        except httpx.HTTPError as e:
            return str(ip), f"error: {e!r}"

    async with httpx.AsyncClient(timeout=PUSH_TIMEOUT) as client:
        results = await asyncio.gather(*(push(client, ip) for ip in IP_SURROGATES))
    # result will be : {ip1: "error: error | ok", ip2: "error: error | ok", ...}
    return dict(results)


@app.get("/image")
def list_images():
    return sorted(p.stem for p in IMAGES_DIR.glob("*.jpg") if p.stem != "404")


@app.get("/image/{name}")
def get_image(name: str):
    path = image_path(name)
    if not path.is_file():
        return FileResponse(
            IMAGES_DIR / "404.jpg", media_type="image/jpeg", status_code=404
        )
    return FileResponse(path, media_type="image/jpeg")


@app.post("/image/{name}", status_code=201)
async def upload_image(name: str, file: UploadFile):
    """Called by the producer: store the image, then push it to the surrogates."""
    # gets the image sent by the producer and pushes it everywhere
    path = image_path(name)
    if file.content_type != "image/jpeg":
        raise HTTPException(status_code=415, detail="only image/jpeg is supported")

    content = await file.read()
    path.write_bytes(content)

    return {
        "image": name,
        "surrogates": await push_to_surrogates("POST", name, content),
    }


@app.delete("/image/{name}")
async def delete_image(name: str):
    """Called by the producer: remove the image here and on every surrogate."""
    # deletes the image sent by the producer and pushes it everywhere
    path = image_path(name)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="image not found")

    path.unlink()

    return {"image": name, "surrogates": await push_to_surrogates("DELETE", name)}
