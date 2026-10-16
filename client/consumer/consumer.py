# consumer.py - v1.0
import requests
import time
import hashlib

def test_single_request(url):
    """
    Envoie une requête GET simple, mesure la latence, 
    le code HTTP et calcule un hash du contenu reçu.
    """
    print(f"[v1.0] Envoi de la requête vers : {url}")
    start_time = time.time()
    
    try:
        response = requests.get(url, timeout=5)
        duration = (time.time() - start_time) * 1000 # en millisecondes
        
        content_hash = hashlib.md5(response.content).hexdigest()
        
        print(f" -> Status: {response.status_code}")
        print(f" -> Latence: {duration:.2f} ms")
        print(f" -> Hash MD5: {content_hash[:8]}...")
        
        return {
            "status": response.status_code,
            "latency": duration,
            "hash": content_hash
        }
    except requests.exceptions.RequestException as e:
        print(f" -> Erreur de connexion : {e}")
        return None

if __name__ == "__main__":
    # Test d'un fichier inexistant (Phase 0 / Phase 1)
    test_single_request("http://localhost:8080/fichier_inexistant.mp4")