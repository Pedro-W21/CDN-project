LOCAL_TESTING = True

import ipaddress
import re
from pathlib import Path

from fastapi import HTTPException


def image_path(name: str) -> Path:
    if not VALID_NAME.match(name):
        raise HTTPException(status_code=400, detail="invalid image name")
    return IMAGES_DIR / f"{name}.jpg"


def get_members(name):
    for cluster, members in CLUSTERS.items():
        if name in members:
            return cluster, members
    raise SystemExit(f"{name} n'appartient à aucun cluster de config.py")


# Only simple names, so "../../etc/passwd" can't escape IMAGES_DIR
VALID_NAME = re.compile(r"^[A-Za-z0-9_-]+$")
IMAGES_DIR = Path("images")

# Port every node (origin and surrogates) listens on
PUSH_TIMEOUT = 5.0
CACHE_MAX_BYTES = 5 * 1024 * 1024


CLUSTERS = {
    "paris": {
        "C1-S1": ipaddress.IPv6Address("2001:db8:1::2"),
        "C1-S2": ipaddress.IPv6Address("2001:db8:1::3"),
        "C1-S3": ipaddress.IPv6Address("2001:db8:1::4"),
        "C1-S4": ipaddress.IPv6Address("2001:db8:1::5"),
    },
    "lyon": {
        "C3-S1": ipaddress.IPv6Address("2001:db8:2::2"),
        "C3-S2": ipaddress.IPv6Address("2001:db8:2::3"),
        "C3-S3": ipaddress.IPv6Address("2001:db8:2::4"),
        "C3-S4": ipaddress.IPv6Address("2001:db8:2::5"),
    },
}

# Liste à plat de tous les surrogates (utile pour le producer : purge sur tous)
IP_SURROGATES = [ip for members in CLUSTERS.values() for ip in members.values()]
IP_SERVICE = ipaddress.IPv6Address("2001:db8::1")
IP_ORIGIN_SERVER = ipaddress.IPv6Address("2001:db8::5")


def node_url(ip: ipaddress.IPv6Address) -> str:
    # IPv6 literals must be wrapped in brackets inside a URL
    return f"http://[{ip}]:{HTTP_PORT}"


HTTP_PORT = 8000
URL_IMAGE_LIST = f"{node_url(IP_ORIGIN_SERVER)}/image"
URL_IMAGE_GET = lambda image_name: f"{node_url(IP_SERVICE)}/image/{image_name}"
URL_IMAGE_POST = lambda image_name: f"{node_url(IP_ORIGIN_SERVER)}/image/{image_name}"
URL_ORIGIN = node_url(IP_ORIGIN_SERVER)

STARTUP_TIMER = 120
