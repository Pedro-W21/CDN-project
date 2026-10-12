import requests
import time
import hashlib
import concurrent.futures

def fetch_file(url, expected_hash=None):
    """
    Simule un client demandant un fichier au CDN et mesure la latence.
    """
    start_time = time.time()
    try:
        response = requests.get(url, timeout=5)
        latency = (time.time() - start_time) * 1000  # Latence en millisecondes
        status = response.status_code
        content_hash = hashlib.md5(response.content).hexdigest()
        
        print(f"[{status}] {url} | Latence: {latency:.2f}ms | Hash: {content_hash[:8]}")
        
        return {
            "status": status,
            "latency": latency,
            "hash": content_hash
        }
    except requests.exceptions.RequestException as e:
        print(f"Erreur de connexion à {url}: {e}")
        return None