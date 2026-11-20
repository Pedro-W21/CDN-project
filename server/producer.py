import io
import random
from time import sleep, time

import requests
from config import LOCAL_TESTING, STARTUP_TIMER, URL_IMAGE_POST
from PIL import Image

sleep(STARTUP_TIMER)
publishFrenchContent = True
getNameWithCountry = lambda isFrench, name : "FR_" + name if isFrench else "EN_" + name

while True:
    try:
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
            t = int(time())
            publishFrenchContent = not publishFrenchContent
            name = getNameWithCountry(publishFrenchContent, f'noise{t}.jpg')
            response = requests.post(
                f"{URL_IMAGE_POST(name)}",
                files={"file": (name, buffer, "image/jpeg")},
            )
            print(f"[producer.py] published {name} image to origin")

        print("[producer.py]", response.status_code, response.text)

    except Exception as e:
        print(f"Restarting work in 5 seconds because of... {e}")
    sleep(5)
