from time import sleep

import requests

from config import LOCAL_TESTING, STARTUP_TIMER, URL_IMAGE_GET, URL_IMAGE_LIST

sleep(STARTUP_TIMER)

while True:
    try:
        if LOCAL_TESTING:
            response = requests.get("http://localhost:8000/image")
        else:
            response = requests.get(URL_IMAGE_LIST)
        images = response.json()

        sleep(5)

        for name in images:
            print("getting the image : ", name)
            if LOCAL_TESTING:
                response = requests.get(f"http://localhost:8000/image/{name}")
            else:
                response = requests.get(URL_IMAGE_GET(name))

            if response.status_code == 200:
                with open(f"{name}.jpg", "wb") as f:
                    f.write(response.content)
            else:
                print("Image not found:", response.status_code)
    except Exception as e:
        print(f"Restarting work in 5 seconds because of... {e}")
        sleep(5)