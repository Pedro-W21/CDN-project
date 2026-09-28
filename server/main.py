from fastapi import FastAPI, HTTPException

app = FastAPI()


@app.get("/")
def read_root():
    raise HTTPException(
        status_code=404,
        detail=f"Item not found on the server"
    )
    return {"Hello": "World"}



@app.get("/items/{item_id}")
async def read_item(item_id: str):
    raise HTTPException(
        status_code=404,
        detail=f"Item '{item_id}' not found on the server"
    )

    return {"item":item_id}
