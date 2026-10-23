import os
from time import sleep
import requests
from config import LOCAL_TESTING, HTTP_PORT, IP_ORIGIN_SERVER, node_url

ASSETS_DIR = "assets"

def get_origin_url():
    if LOCAL_TESTING:
        return f"http://localhost:{HTTP_PORT}"
    else:
        return node_url(IP_ORIGIN_SERVER)

def run_producer():
    origin_url = get_origin_url()
    print(f"[Producer] Démarrage. Cible Origin: {origin_url}", flush=True)

    while True:
        if not os.path.exists(ASSETS_DIR):
            print(f"[Producer] Erreur: Le dossier '{ASSETS_DIR}' est introuvable.", flush=True)
            sleep(5)
            continue

        # Lister tous les fichiers du dossier assets
        files = [f for f in os.listdir(ASSETS_DIR) if os.path.isfile(os.path.join(ASSETS_DIR, f))]
        
        if not files:
            print(f"[Producer] Aucun fichier trouvé dans le dossier '{ASSETS_DIR}'.", flush=True)
            sleep(5)
            continue

        # Parcourir et envoyer chaque fichier trouvé
        for filename in files:
            file_path = os.path.join(ASSETS_DIR, filename)
            
            # Sépare le nom de l'extension (ex: "sample.jpg" -> name="sample", ext=".jpg")
            name, ext = os.path.splitext(filename)
            
            # Lecture des octets du fichier
            with open(file_path, "rb") as f:
                file_bytes = f.read()

            # Envoi vers l'origine via POST /image/name[cite: 12]
            post_url = f"{origin_url}/image/{name}"
            try:
                response = requests.post(
                    post_url,
                    files={"file": (filename, file_bytes, "image/jpeg")},
                    timeout=5
                )
                print(f"[Producer] POST /{name} ({filename}) -> Status: {response.status_code} | {response.text}", flush=True)
            except requests.exceptions.RequestException as e:
                print(f"[Producer] Erreur de connexion vers l'origine pour {filename}: {e}", flush=True)

        # Pause de 10 secondes avant de relancer un cycle de vérification/envoi de tous les assets
        sleep(10)

if __name__ == "__main__":
    run_producer()