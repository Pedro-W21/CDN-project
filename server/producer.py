import io
import json
import random
from time import sleep, time

import requests
from config import FULL_PATH_TEST, LOCAL_TESTING, STARTUP_TIMER, URL_IMAGE_POST
from PIL import Image

sleep(STARTUP_TIMER)
publishFrenchContent = True
getNameWithCountry = lambda isFrench, name : "FR_" + name if isFrench else "EN_" + name

counter = 0
dataBase = []


# ------- FIRST TEST
print("[producer.py] - FIRST TEST")
image = Image.frombytes(
    "RGB", (100, 100), bytes(random.getrandbits(8) for _ in range(100 * 100 * 3))
)

buffer = io.BytesIO()
image.save(buffer, format="JPEG")
buffer.seek(0)
t = int(time())
publishFrenchContent = not publishFrenchContent
name = getNameWithCountry(publishFrenchContent, f'noise{t}.jpg')

test = 0
while test < 1:
    try:
        response = requests.post(
            f"{URL_IMAGE_POST(name)}",
            files={"file": (name, buffer, "image/jpeg")},
        )
        real_name = json.loads(response.text).get("image")
        dataBase.append(real_name)
        print(f"[producer.py] - POST image/{real_name} to origin")
        test+=1
    except Exception as e:
        print(f"Restarting work in 5 seconds because of... {e}")


sleep(30)

while test < 2:
    name = dataBase[0]
    try:
        response = requests.post(
            f"{URL_IMAGE_POST(name)}",
            files={"file": (name, buffer, "image/jpeg")},
        )
        real_name = json.loads(response.text).get("image")
        dataBase.append(real_name)
        print(f"[producer.py] - POST image/{real_name} to origin")
        test+=1
    except Exception as e:
        print(f"Restarting work in 5 seconds because of... {e}")
sleep(FULL_PATH_TEST)

while True:
    size = (random.randint(200, 400), random.randint(200, 400)) if counter % 10 != 0 else (1024, 1024)

    counter += 1
    image = Image.frombytes(
        "RGB", (size[0], size[1]), bytes(random.getrandbits(8) for _ in range(size[0] * size[1] * 3))
    )

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG")
    buffer.seek(0)
    try:

        if LOCAL_TESTING:
            response = requests.post(
                "http://localhost:8000/image/noise",
                files={"file": ("noise.jpg", buffer, "image/jpeg")},
            )
        else:
            if counter % 10 == 0:
                name = dataBase[0]
            else:
                # Integer timestamp: a "." would be rejected by VALID_NAME in config.py
                t = int(time())
                publishFrenchContent = not publishFrenchContent
                name = getNameWithCountry(publishFrenchContent, f'noise{t}.jpg')

            response = requests.post(
                f"{URL_IMAGE_POST(name)}",
                files={"file": (name, buffer, "image/jpeg")},
            )
            real_name = json.loads(response.text).get("image")
            dataBase.append(real_name)
            print(f"[producer.py] - POST image/{real_name} to origin")

    except Exception as e:
        print(f"Restarting work in 5 seconds because of... {e}")
    sleep(1)
    # sleep(5)
