# `origin_server.py`
### Run:  
`uv run uvicorn origin_server:app --host :: --port 8000`
### Interraction 
receive `GET     /image/name `-> sends the image "name"
receive `GET     /images     `-> sends the list of images
receive `POST    /image/name `-> downloads the image "name"
receive `DELETE  /image/name `-> deletes the image "name"

# `surrogate.py`
### Run:

### Interaction
receive `GET     /{any path}`    -> sends the content for this path (e.g. `/image/name`, `/image`)
                                    - not the owner: asks the owner surrogate (rendezvous hashing), falls back to the origin if the owner is unreachable
                                    - owner: sends it from the cache (HIT), or fetches it from the origin and caches it (MISS)
                                    - only 200 responses are cached (404 and errors are not)
receive `GET     /{any path}` with header `X-Internal: 1`-> request coming from another surrogate: always served locally, never relayed again (avoids loops)
receive `DELETE  /purge/{path}`  -> removes `/{path}` from this surrogate's cache only (e.g. `DELETE /purge/image/name`); does not touch the origin, must be sent to every surrogate by the producer after an upload or delete

### Response headers
`X-Cache`      -> HIT / MISS / PEER-HIT / PEER-MISS / FALLBACK / ERROR
`X-Surrogate`  -> name of the surrogate that answered
`X-Owner`      -> URL of the surrogate that owns the content
`X-Internal`   -> 1 / 0