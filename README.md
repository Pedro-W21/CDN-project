# CDN-project

This is the git repository for group 1 of the CDN project in 5TC

Members are : Paul TREUTENAERE, Roger Marius RAZAFINDRABETANY, Théophile WACHTEL, Pierre WEISSE

# How to run

### Startup
With python 3.12.x run 
```bash
# build the images
./build.sh

# deploy the network clab configuration
pip install -r configuration_generation/requirements.txt
python GenerateRouterConfig.py cfg format/incroyable_config_mini.json .
containerlab deploy -f configuration_generation/generated_clab_conf/lab.clab.yaml
```

### Demo 
all information are in the logs of the routers and pcs.
consumer.py -> prints on each GET 
producer.py -> prints on each POST
origin.py   -> prints on each GET received & sent and on each DELETE sent
surrogate.py-> prints : 
  - on each GET it serves itself or forwards to the owner surrogate of its cluster
  - on each LRU removal 
  - uvicorn also logs every request it receives, with the client IP and the status code
  - shows live cache view on `python visualize_cache.py`

prints are under the format : 
 - HTTP_PORT origin={IP_ORIGIN_SERVER} surrogates={IP_SURROGATES} cache=...  | on startup of origin.py and surrogate.py
 - [ X.py ] - GET/POST/.../url to/from Y                            | X & Y in {consumer, surrogate, producer, origin}
 - a table for the cache visualization 

# Code 
### consumer.py
GET /image to get the list of images 
for each name in image_list : 
    GET /image/name to get the name 

### producer.py
Every 1 second
    POST /image/name to post a new image to origin
Every 10 iteration 
    POST /image/existing_name to change its size to 1024x1024

### origin.py
DELETE /image/name to surrogates when receives an update
GET /image/name to surrogates when asked 

### surrogate.py
GET /image/name from a consumer 
    uses rendezvous hashing to determine the owner of the image
    if I am the owner : 
        if /image/name in cache -> reply from cache 
        else GET /image/name to origin, then cache it
    else : 
        GET /image/name to owner
        if owner unreachable serve as if i am the owner
DELETE /purge/image/name
    remove /image/name from cache
Cache management : 
    Before adding an image, remove the LRU ones until there is enough 
    space for the new image in cache

# Annexe
OX = origin server X
CX-SY = cluster X surrogate Y
PX = producer X
CX = consumer X
RX = backbone router X
