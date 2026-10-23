import os
from time import sleep
import requests
from config import LOCAL_TESTING, HTTP_PORT, IP_ORIGIN_SERVER, node_url

# Dossier contenant les assets locaux du producteur
ASSETS_DIR = "assets"
IMAGE_NAME = "sample"  # Nom fixe pour tester la mise à jour du même contenu

def get_origin_url():
    if LOCAL_TESTING:
        return f"http://localhost:{HTTP_PORT}"
    else:
        return node_url(IP_ORIGIN_SERVER)

def run_producer():
    origin_url = get_origin_url()
    file_path = os.path.join(ASSETS_DIR, f"{IMAGE_NAME}.jpg")

    print(f"[Producer] Démarrage. Cible Origin: {origin_url}", flush=True)

    while True:
        if not os.path.exists(file_path):
            print(f"[Producer] Erreur: Le fichier '{file_path}' est introuvable dans le dossier assets.", flush=True)
            sleep(5)
            continue

        # Lecture du fichier statique local
        with open(file_path, "rb") as f:
            file_bytes = f.read()

        # Envoi de la mise à jour à l'origine (POST /image/name)
        post_url = f"{origin_url}/image/{IMAGE_NAME}"
        try:
            response = requests.post(
                post_url,
                files={"file": (f"{IMAGE_NAME}.jpg", file_bytes, "image/jpeg")},
                timeout=5
            )
            print(f"[Producer] POST /{IMAGE_NAME} -> Status: {response.status_code} | {response.text}", flush=True)

        except requests.exceptions.RequestException as e:
            print(f"[Producer] Erreur de connexion vers l'origine : {e}", flush=True)

        # Pause avant de vérifier si le fichier a été modifié sur le disque
        sleep(10)

if __name__ == "__main__":
    run_producer()