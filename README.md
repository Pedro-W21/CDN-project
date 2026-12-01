# CDN-project

This is the git repository for group 1 of the CDN project in 5TC

Members are : Paul TREUTENAERE, Roger Marius RAZAFINDRABETANY, Théophile WACHTEL, Pierre WEISSE


## Startup
With python 3.12.x installed, within the root of this repo run 
```bash
# build the images
./build.sh

# go to the config generator
cd configuration_generation
# create a venv, if your OS supports it you can replace `python` with `python3.12` here to target the correct version if you have multiple
python -m venv .venv
source .venv/bin/activate
# install requirements
pip install -r requirements.txt
# run the config generation code
python code/GenerateRouterConfig.py cfg format/incroyable_config_mini.json
# deploy the generated lab
cd generated_clab_conf
containerlab deploy 
```

## Network Topology
The network topology described by the intent file resulting in this project's target lab is as follows :

![Network topology](network_diagram.png "Network diagram for the demo network")

Routing takes roughly 2 to 3 minutes to converge on development machines. The routing containers (hostnames prefixed with R) use FRRouting. In order to shut down any given link you can run these commands in any of the routers containers :

```
vtysh
conf t
interface <interface_name>
shutdown
```

All routing is done on IPv6, which allows any network interface to have multiple IPs (like surrogates which have both the service IP and their unique IP)

CDN requests are addressed to the CDN service IP, which is routed to with BGP Anycast.

Inside of each cluster, HTTP flows are automatically roughly balanced between all surrogates by relying on ECMP.


## Caching

Our caching works as follows :
- a surrogate receives a request for a specific image
- if the image isn't in its cache, it will first look to another surrogate in its own cluster, with a hash-based approach
- if the image isn't in the cache of that other surrogate (or the hash indicates it should be in its own cache), it will get the image from the origin server, which stores a copy of all images.
- now that it has the image, if the image is too large to fit in the remaining space in its cache (as configured), then it will evict one or more images from the cache based on a Least Recently Used strategy.
    - note : our LRU algorithm relies on a Python feature that makes dictionaries insertion-ordered for iteration. This only works in python 3.6+
- if an image is updated at the origin server, the origin server will send a DELETE command to all known surrogates unique adresses. They will evict the image from their caches and only get it back once it is asked for.

## Demo 
all information are in the logs of the routers and pcs.
- consumer.py -> prints on each GET 
- producer.py -> prints on each POST
- origin.py   -> prints on each GET received & sent and on each DELETE sent
- surrogate.py-> prints : 
  - on each GET it serves itself or forwards to the owner surrogate of its cluster
  - on each LRU removal 
  - uvicorn also logs every request it receives, with the client IP and the status code
  - You can see the live cache view of any surrogate by running `python visualize_cache.py` **inside** the surrogate's container
    - helper command : `docker exec -it clab-default-cdn-lab-CX-SY python visualize_cache.py` (replace `X` and `Y` with the cluster and surrogate of your choosing)
    - warning : `visualize_cache.py` only shows as many cache entries as your terminal's height allows.

prints are under the format : 
 - HTTP_PORT origin={IP_ORIGIN_SERVER} surrogates={IP_SURROGATES} cache=...  | on startup of origin.py and surrogate.py
 - [ X.py ] - GET/POST/.../url to/from Y                            | X & Y in {consumer, surrogate, producer, origin}
 - a table for the cache visualization 


## Shutdown

in order to shut down the lab, in your generated config's directory simply run :

```bash
containerlab destroy cleanup
# (optional) to exit the venv
deactivate
```

# Code 
### consumer.py
Every 5 seconds :
- GET {origin}/image to get the list of images 
- for each name in image_list : 
    - GET {service IP}/image/name to get the name 

### producer.py
Every 1 second
- POST {origin}/image/name to post a new image to origin

Every 10 iteration 
- POST {origin}/image/existing_name to change its size to 1024x1024

### origin.py
DELETE {surrogate}/image/name to every surrogate when it receives an update

GET /image/name to surrogates when asked 

### surrogate.py
GET /image/name from a consumer 
- uses rendezvous hashing to determine the owner of the image
- if I am the owner : 
    - if /image/name in cache -> reply from cache 
        - else GET /image/name to origin, then cache it
    - else : 
        - GET /image/name to owner
        - if owner unreachable serve as if i am the owner

DELETE /purge/image/name
- remove /image/name from cache

Cache management : 
- Before adding an image, remove the LRU ones until there is enough 
- space for the new image in cache

# Annexes

## Hostname convention
OX = origin server X

CX-SY = cluster X surrogate Y

PX = producer X

CX = consumer X

RX = backbone router X
