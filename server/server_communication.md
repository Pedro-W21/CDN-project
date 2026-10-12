# `origin_server.py`
### Run:  
`uv run uvicorn origin_server:app --host :: --port 8000`
### Interraction 
receive `GET     /image/name `-> sends the image "name"
receive `GET     /images     `-> sends the list of images
receive `POST    /image/name `-> downloads the image "name"
receive `DELETE  /image/name `-> deletes the image "name"