import os
from time import sleep, time_ns

from config import (
    HTTP_PORT,
    IMAGES_DIR,
    IP_ORIGIN_SERVER,
    IP_SURROGATES,
    STARTUP_TIMER,
    image_path,
)
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse

app = FastAPI()


def get_real_name(name: str):
    path = IMAGES_DIR 
    
    if not path.exists():
        return name
    path = path / name
    a = f"{path.stem}-{time_ns()}{path.suffix}"
    print(a)
    return a


@app.get("/image")
def list_images():
    print("[origin.py] Consumer get images")
    return sorted(p.stem for p in IMAGES_DIR.glob("*.jpg") if p.stem != "404")


@app.get("/image/{name}")
def get_image(name: str):
    """Called by a surrogate on a cache miss: the image is only sent on request."""
    path = image_path(name)
    if not path.is_file():
        return FileResponse(
            IMAGES_DIR / "404.jpg", media_type="image/jpeg", status_code=404
        )
    print(f"Surrogate GET /image/{name}")
    return FileResponse(path, media_type="image/jpeg")


@app.post("/image/{name}", status_code=201)
async def upload_image(name: str, file: UploadFile):
    """Called by the producer: store the image. Surrogates fetch it later with a GET."""
    real_name = get_real_name(name)
    if name == real_name:
        await delete_image(name)

    if file.content_type != "image/jpeg":
        raise HTTPException(status_code=415, detail="only image/jpeg is supported")

    content = await file.read()
    path = image_path(real_name)
    path.write_bytes(content)

    print(f"[origin.py] Producer POST /image/{real_name}")
    return {"image": real_name}


@app.delete("/image/{name}")
async def delete_image(name: str):
    """Called by the producer: remove the image from the origin."""
    path = image_path(name)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="image not found")

    path.unlink()

    print(f"[origin.py] Producer DELETE /image/{name}")
    return {"image": name}


if __name__ == "__main__":
    import uvicorn

    sleep(STARTUP_TIMER)

    print(
        f"{HTTP_PORT} origin={IP_ORIGIN_SERVER} surrogates={IP_SURROGATES}",
        flush=True,
    )
    uvicorn.run(app, host="::", port=HTTP_PORT)
