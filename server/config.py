import ipaddress
import re
from pathlib import Path

from fastapi import HTTPException


def image_path(name: str) -> Path:
    if not VALID_NAME.match(name):
        raise HTTPException(status_code=400, detail="invalid image name")
    return IMAGES_DIR / f"{name}.jpg"


URL_IMAGE_SEND_LIST = "/send-liste"

# Port every node (origin and surrogates) listens on
HTTP_PORT = 8000
IMAGES_DIR = Path("images")
PUSH_TIMEOUT = 5.0

# Only simple names, so "../../etc/passwd" can't escape IMAGES_DIR
VALID_NAME = re.compile(r"^[A-Za-z0-9_-]+$")

IP_ORIGIN_SERVER = ipaddress.IPv6Address("2001:db8::1")

IP_SURROGATES = {
    "riri": ipaddress.IPv6Address("2001:db8::2"),
    "loulou": ipaddress.IPv6Address("2001:db8::3"),
    "fifi": ipaddress.IPv6Address("2001:db8::4"),
}


def node_url(ip: ipaddress.IPv6Address) -> str:
    # IPv6 literals must be wrapped in brackets inside a URL
    return f"http://[{ip}]:{HTTP_PORT}"
