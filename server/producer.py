import os
from time import sleep
import requests
from config import LOCAL_TESTING, HTTP_PORT, IP_ORIGIN_SERVER, IP_SURROGATES, node_url

# Dossier contenant les assets locaux du producteur
ASSETS_DIR = "assets"
IMAGE_NAME = "sample"  # Nom fixe pour tester la mise à jour du même contenu

def get_origin_url():
    if LOCAL_TESTING:
        return f"http://localhost:{HTTP_PORT}"
    else:
        return node_url(IP_ORIGIN_SERVER)

def get_surrogate_urls():
    if LOCAL_TESTING:
        # En test local Docker Compose, on liste les ports des surrogates
        return ["http://localhost:8081", "http://localhost:8082"]
    else:
        return [node_url(ip) for ip in IP_SURROGATES.values()]

def purge_surrogates(image_path_str):
    """
    Envoie une requête de purge à chaque surrogate pour s'assurer 
    qu'ils ne servent plus l'ancienne version mise en cache.
    """
    surrogates = get_surrogate_urls()
    for s_url in surrogates:
        purge_url = f"{s_url}/purge{image_path_str}"
        try:
            res = requests.delete(purge_url, timeout=3)
            print(f"[Producer] Purge envoyée à {purge_url} -> Status: {res.status_code}", flush=True)
        except Exception as e:
            print(f"[Producer] Échec de la purge vers {s_url}: {e}", flush=True)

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

            if response.status_code in [200, 201]:
                # Étape indispensable : purger les caches des surrogates après la mise à jour
                purge_surrogates(f"/image/{IMAGE_NAME}")

        except requests.exceptions.RequestException as e:
            print(f"[Producer] Erreur de connexion vers l'origine : {e}", flush=True)

        # Pause avant de vérifier si le fichier a été modifié sur le disque
        sleep(10)

if __name__ == "__main__":
    run_producer()