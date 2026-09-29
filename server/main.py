from fastapi import FastAPI
from fastapi.responses import FileResponse

app = FastAPI()

pics = {
    "cat": "images/cat.jpg"
}

@app.get("/")
def read_root():
    return {"Hello": "World"}

@app.get("/images/{pic_name}")
async def read_item(pic_name: str):
    if pic_name not in pics:
        return FileResponse(
            "images/404.jpg",
            media_type="image/jpeg",
            status_code=404
        )

    return FileResponse(
        pics[pic_name],
        media_type="image/jpeg"
    )

