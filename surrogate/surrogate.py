import os, time, threading, hashlib,urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

#défini l'adresse dus serveur origin
#utilise la variable d'environnement ORIGIN pour plus tard
ORIGIN = os.environ.get("ORIGIN", "http://192.168.3.2:8080").rstrip("/") 
#déifini la durée de vie du cache (en sec)
#utilise la variable d'environnement TTL poour plus tard
TTL = int(os.environ.get("TTL", "60"))
#défini le port d'entrée du surrogate
PORT = int(os.environ.get("PORT", "8080"))
NAME = os.environ.get("NAME", os.uname().nodename)

# URL de ce surrogate + liste de tous les membres du cluster (lui compris)
SELF   = os.environ.get("SELF_URL", "").rstrip("/")
PEERS  = [p.strip().rstrip("/") for p in os.environ.get("PEERS", "").split(",") if p.strip()]
if SELF and SELF not in PEERS:
    PEERS.append(SELF)

cache = {} # (expiration, status, content-type, corps)
# mécanisme de protection pour lock entre deux threads
lock = threading.Lock()

def owner_of(path):
    """Rendezvous hashing : le membre au meilleur score est le propriétaire."""
    return max(PEERS, key=lambda p: hashlib.sha256((p + path).encode()).digest())

# classe pour gérrer les requêtes HTTP entrantes
class Handler(BaseHTTPRequestHandler):
    # méthode appelée quand le surrogate recoit une requete HTTP GET
    def do_GET(self):
        now = time.time() # sert à comparer avec l'expiration du cache
        with lock: # utilisation du thread pour éviter accès concurrent au cache
            # on cherche dans cache la clé correspondant au chemin demandé
            entry = cache.get(self.path)

        # cas du cache HIT
        if entry and entry[0] > now: #on check si l'entrée est encore valide (non expirée)
            # on renvoie la réponse au client avec status, content-type et corps de la réponse
            # code HIT pour dire que la réponse vient du cache
            return self.reply(entry[1], entry[2], entry[3], "HIT")

        # cas du cache MISS

        # on demande aux autres surrogate avant de demanader au origin server
        try:
            # construit URL et fait requette HTTP vers lui avec timeout de 5 sec
            # la réponse est stockée dans r
            with urllib.request.urlopen(ORIGIN + self.path, timeout=5) as r:
                status = r.status # code HTTP réponse (200, 404, 500, etc.)
                # lit le header content-type du origin sinon valuer par défaut (pour savoir le type de contenu)
                ctype = r.headers.get("Content-Type", "application/octet-stream") 
                # lit tout le contenu de réponse du origin server et le stocke dans body (image)
                body = r.read()
        except urllib.error.HTTPError as e:
            # on crée une réponse erreur exploitable pour le client
            status, ctype, body = e.code, "text/plain", e.read()
        except Exception as e:
            # meme chose si erreur de timeout ou autre problème de connexion
            return self.reply(502, "text/plain", f"Origin unreachable: {e}\n".encode(), "ERROR")

        # On met en cache que les 200 OK
        if status == 200:
            with lock:
                # la clé du cache est le chemin demandé (self.path)
                cache[self.path] = (now + TTL, status, ctype, body)
        # on renvoie la réponse au client
        self.reply(status, ctype, body, "MISS")

    def reply(self, status, ctype, body, xcache):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Cache", xcache)
        self.send_header("X-Surrogate", NAME)
        self.end_headers()
        self.wfile.write(body)

    # log a chaque envoi du surrogate
    def log_message(self, fmt, *args):
        print(f"[{NAME}] {self.client_address[0]} {self.path} -> {args[1]}", flush=True)

if __name__ == "__main__":
    print(f"[{NAME}] écoute sur :{PORT}, origin={ORIGIN}, TTL={TTL}s", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()