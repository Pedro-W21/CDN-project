import io
import random
import time

import requests
from PIL import Image

from config import LOCAL_TESTING, URL_IMAGE_POST

while True:
    image = Image.frombytes(
        "RGB", (256, 256), bytes(random.getrandbits(8) for _ in range(256 * 256 * 3))
    )

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG")
    buffer.seek(0)

    if LOCAL_TESTING:
        response = requests.post(
            "http://localhost:8000/image/noise",
            files={"file": ("noise.jpg", buffer, "image/jpeg")},
        )
    else:
        # Integer timestamp: a "." would be rejected by VALID_NAME in config.py
        t = int(time.time())
        response = requests.post(
            f"{URL_IMAGE_POST(f'noise{t}')}",
            files={"file": (f"noise{t}.jpg", buffer, "image/jpeg")},
        )

    print(response.status_code, response.text)
    time.sleep(5)
