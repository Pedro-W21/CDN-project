from pathlib import Path

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import IMAGES_DIR, VALID_NAME

app = FastAPI()


def image_path(name: str) -> Path:
    if not VALID_NAME.match(name):
        raise HTTPException(status_code=400, detail="invalid image name")
    return IMAGES_DIR / f"{name}.jpg"


@app.get("/image")
def list_images():
    return sorted(p.stem for p in IMAGES_DIR.glob("*.jpg") if p.stem != "404")


@app.get("/image/{name}")
def get_image(name: str):
    """Called by a surrogate on a cache miss: the image is only sent on request."""
    path = image_path(name)
    if not path.is_file():
        return FileResponse(
            IMAGES_DIR / "404.jpg", media_type="image/jpeg", status_code=404
        )
    return FileResponse(path, media_type="image/jpeg")


@app.post("/image/{name}", status_code=201)
async def upload_image(name: str, file: UploadFile):
    """Called by the producer: store the image. Surrogates fetch it later with a GET."""
    path = image_path(name)
    if file.content_type != "image/jpeg":
        raise HTTPException(status_code=415, detail="only image/jpeg is supported")

    content = await file.read()
    path.write_bytes(content)

    return {"image": name}


@app.delete("/image/{name}")
async def delete_image(name: str):
    """Called by the producer: remove the image from the origin."""
    path = image_path(name)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="image not found")

    path.unlink()

    return {"image": name}

if __name__ == "__main__":
    import uvicorn
    print(f"[{NAME}] :{PORT} origin={ORIGIN} ttl={TTL}s membres={PEERS}", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=PORT)