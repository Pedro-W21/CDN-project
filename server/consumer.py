from time import sleep

import requests
from config import LOCAL_TESTING, REGION, STARTUP_TIMER, URL_IMAGE_GET, URL_IMAGE_LIST

sleep(STARTUP_TIMER)


def region_filter(images: list[str], counter:int) -> list[str]:
    region_images = list(filter(lambda name : name.startswith(REGION), images))
    if counter % 10 == 0:
        extraregion_images = list(filter(lambda name : not name.startswith(REGION), images))
        index_range = len(extraregion_images) // 5
        region_images += extraregion_images[0:index_range]
    return region_images
    

counter = 0
while True:
    try:
        if LOCAL_TESTING:
            response = requests.get("http://localhost:8000/image")
        else:
            response = requests.get(URL_IMAGE_LIST)
        images = response.json()

        counter += 1
        print(f"[consumer.py - region : {REGION}] Going to fetch other region in {10 - counter % 10} steps")
        images = region_filter(images, counter)

        sleep(5)

        for name in images:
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