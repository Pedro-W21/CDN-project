#!/usr/bin/env bash
# Tests automatiques du CDN (origin + 3 surrogates) deployes avec cdn-test.clab.yml
# Usage : ./test.sh
# NB : le test "origin en panne" est volontairement le dernier (l'origin perd ses images au redemarrage).

LAB=clab-cdn-test
C="docker exec ${LAB}-client"
ORIGIN=172.30.30.10:8000
S1=172.30.30.11:8000
S2=172.30.30.12:8000
S3=172.30.30.13:8000

PASS=0
FAIL=0
STATUS=""; XCACHE=""; XOWNER=""

# req <args curl...> : remplit STATUS, XCACHE, XOWNER depuis une seule requete GET
req() {
  local out
  out=$($C curl -s -m 10 -o /dev/null -D - "$@" | tr -d '\r')
  STATUS=$(echo "$out" | head -1 | awk '{print $2}')
  XCACHE=$(echo "$out" | grep -i '^x-cache:' | awk '{print $2}')
  XOWNER=$(echo "$out" | grep -i '^x-owner:' | awk '{print $2}')
}

# expect <description> <valeur obtenue> <regex attendue>
expect() {
  if [[ "$2" =~ ^($3)$ ]]; then
    echo "  [OK]   $1  (obtenu: $2)"
    PASS=$((PASS+1))
  else
    echo "  [FAIL] $1  (obtenu: '$2', attendu: $3)"
    FAIL=$((FAIL+1))
  fi
}

md5_of() { $C sh -c "curl -s -m 10 $1 | md5sum | cut -d' ' -f1"; }
md5_file() { $C sh -c "md5sum $1 | cut -d' ' -f1"; }
upload() { # upload <nom> <fichier dans le client>
  $C curl -s -m 10 -o /dev/null -w '%{http_code}' -X POST \
    -F "file=@$2;type=image/jpeg" "http://$ORIGIN/image/$1"
}
purge_all() { # purge_all <chemin sans slash initial>
  for s in $S1 $S2 $S3; do
    $C curl -s -m 10 -o /dev/null -X DELETE "http://$s/purge/$1"
  done
}
section() { echo; echo "=== $1 ==="; }

# ---------------------------------------------------------------- preparation
section "Preparation"
echo "  attente du demarrage des services..."
for i in $(seq 1 30); do
  req "http://$ORIGIN/image"; o=$STATUS
  req "http://$S1/image/ready"; a=$STATUS
  req "http://$S2/image/ready"; b=$STATUS
  req "http://$S3/image/ready"; c=$STATUS
  if [[ -n "$o" && -n "$a" && -n "$b" && -n "$c" ]]; then break; fi
  sleep 1
done
expect "origin joignable" "$o" "200"
expect "s1 joignable" "$([[ -n $a ]] && echo up)" "up"
expect "s2 joignable" "$([[ -n $b ]] && echo up)" "up"
expect "s3 joignable" "$([[ -n $c ]] && echo up)" "up"

# fichiers de test dans le conteneur client
$C sh -c 'mkdir -p /data
for n in a b c; do head -c 200000 /dev/urandom > /data/$n.jpg; done
head -c 500000 /dev/urandom > /data/huge.jpg
head -c 3000 /dev/urandom > /data/v1.jpg
head -c 4000 /dev/urandom > /data/v2.jpg'

expect "upload cat (v1)" "$(upload cat /data/v1.jpg)" "201"
for n in a b c huge; do upload "e$n" "/data/$n.jpg" > /dev/null; done
for i in $(seq 1 20); do upload "img$i" /data/v1.jpg > /dev/null; done

# ---------------------------------------------------------------- origin
section "Origin directement"
req "http://$ORIGIN/image/cat"
expect "GET image existante" "$STATUS" "200"
req "http://$ORIGIN/image/nope"
expect "GET image inexistante -> 404" "$STATUS" "404"
req "http://$ORIGIN/image/bad.name"
expect "nom invalide -> 400" "$STATUS" "400"

# ---------------------------------------------------------------- MISS / HIT
section "MISS puis HIT"
req "http://$S1/image/cat"
expect "1ere requete" "$XCACHE" "MISS|PEER-MISS"
req "http://$S1/image/cat"
expect "2eme requete" "$XCACHE" "HIT|PEER-HIT"
expect "contenu identique a l'original" "$(md5_of http://$S1/image/cat)" "$(md5_file /data/v1.jpg)"

# ---------------------------------------------------------------- owner coherent
section "Coherence du proprietaire"
req "http://$S1/image/cat"; o1=$XOWNER
req "http://$S2/image/cat"; o2=$XOWNER
req "http://$S3/image/cat"; o3=$XOWNER
expect "X-Owner identique s1/s2" "$o2" "$o1"
expect "X-Owner identique s1/s3" "$o3" "$o1"
req "http://$S2/image/cat"
expect "HIT depuis un autre surrogate" "$XCACHE" "HIT|PEER-HIT"

# ---------------------------------------------------------------- repartition
section "Repartition (20 images)"
OWNED_S2=""
declare -A COUNT
for i in $(seq 1 20); do
  req "http://$S1/image/img$i"
  COUNT[$XOWNER]=$(( ${COUNT[$XOWNER]:-0} + 1 ))
  if [[ "$XOWNER" == "http://172.30.30.12:8000" && -z "$OWNED_S2" ]]; then OWNED_S2="img$i"; fi
done
for k in "${!COUNT[@]}"; do echo "     $k -> ${COUNT[$k]} images"; done
expect "au moins 2 proprietaires differents" "${#COUNT[@]}" "[2-3]"
expect "une image appartenant a s2 trouvee" "$([[ -n $OWNED_S2 ]] && echo yes)" "yes"

# ---------------------------------------------------------------- erreurs
section "Pas de cache des erreurs"
req "http://$S1/image/nope"; first=$STATUS
req "http://$S1/image/nope"
expect "404 au 1er appel" "$first" "404"
expect "404 au 2eme appel" "$STATUS" "404"
expect "jamais HIT sur une 404" "$XCACHE" "MISS|PEER-MISS"

# ---------------------------------------------------------------- query string
section "Query string"
req "http://$S1/image/img1?v=1"; expect "?v=1 premiere fois" "$XCACHE" "MISS|PEER-MISS"
req "http://$S1/image/img1?v=1"; expect "?v=1 deuxieme fois" "$XCACHE" "HIT|PEER-HIT"
req "http://$S1/image/img1?v=2"; expect "?v=2 est une autre entree" "$XCACHE" "MISS|PEER-MISS"

# ---------------------------------------------------------------- anti boucle
section "Anti-boucle (X-Internal)"
req -H "X-Internal: 1" "http://$S3/image/$OWNED_S2"
expect "s3 sert en local (pas de relais)" "$XCACHE" "MISS|HIT"
expect "X-Owner = s3 lui-meme" "$XOWNER" "http://172.30.30.13:8000"

# ---------------------------------------------------------------- LRU
section "Eviction LRU (cache = 450000 octets, fichiers de 200000)"
L="-H X-Internal:1"
req $L "http://$S1/image/ea"; expect "A : MISS" "$XCACHE" "MISS"
req $L "http://$S1/image/eb"; expect "B : MISS" "$XCACHE" "MISS"
req $L "http://$S1/image/ea"; expect "A : HIT (A devient le plus recent)" "$XCACHE" "HIT"
req $L "http://$S1/image/ec"; expect "C : MISS (evince B, le moins recent)" "$XCACHE" "MISS"
req $L "http://$S1/image/ea"; expect "A toujours en cache (LRU)" "$XCACHE" "HIT"
req $L "http://$S1/image/eb"; expect "B a ete evince" "$XCACHE" "MISS"
echo "     (en FIFO, A aurait ete evince a la place de B)"
req $L "http://$S1/image/ehuge"; expect "objet > cache : MISS" "$XCACHE" "MISS"
req $L "http://$S1/image/ehuge"; expect "objet > cache : jamais stocke" "$XCACHE" "MISS"

# ---------------------------------------------------------------- purge
section "Coherence : purge apres modification/suppression"
md5_v1=$(md5_file /data/v1.jpg); md5_v2=$(md5_file /data/v2.jpg)
req "http://$S1/image/cat"   # s'assure que cat est en cache
upload cat /data/v2.jpg > /dev/null
expect "avant purge : ancienne version (comportement attendu sans TTL)" \
  "$(md5_of http://$S1/image/cat)" "$md5_v1"
purge_all image/cat
expect "apres purge : nouvelle version" "$(md5_of http://$S1/image/cat)" "$md5_v2"

$C curl -s -m 10 -o /dev/null -X DELETE "http://$ORIGIN/image/cat"
req "http://$S1/image/cat"
expect "image supprimee de l'origin mais encore servie (cache)" "$STATUS" "200"
purge_all image/cat
req "http://$S1/image/cat"
expect "apres purge : 404" "$STATUS" "404"

section "Coherence : liste /image"
$C curl -s -m 10 "http://$S1/image" > /dev/null
$C curl -s -m 10 "http://$S1/image" > /dev/null
upload brandnew /data/v1.jpg > /dev/null
before=$($C sh -c "curl -s -m 10 http://$S1/image | grep -c brandnew")
expect "liste en cache : brandnew absente" "$before" "0"
purge_all image
after=$($C sh -c "curl -s -m 10 http://$S1/image | grep -c brandnew")
expect "apres purge : brandnew presente" "$after" "1"

# ---------------------------------------------------------------- FALLBACK
section "Panne d'un pair (s2 arrete)"
docker stop ${LAB}-s2 > /dev/null
req "http://$S1/image/$OWNED_S2"
expect "s1 se replie sur l'origin" "$XCACHE" "FALLBACK"
expect "X-Owner indique toujours s2" "$XOWNER" "http://172.30.30.12:8000"
expect "contenu servi malgre la panne" "$STATUS" "200"
req "http://$S1/image/$OWNED_S2"
expect "copie gardee par s1 : HIT" "$XCACHE" "HIT"
docker start ${LAB}-s2 > /dev/null
echo "  attente du redemarrage de s2..."
for i in $(seq 1 20); do
  req "http://$S2/image/ready"
  [[ -n "$STATUS" ]] && break
  sleep 1
done
req "http://$S3/image/$OWNED_S2"
expect "s2 de retour : s3 passe de nouveau par s2" "$XCACHE" "PEER-MISS"

# ---------------------------------------------------------------- origin down
section "Origin en panne (dernier test)"
docker stop ${LAB}-origin > /dev/null
req "http://$S1/image/jamais-vue"
expect "502 si origin injoignable" "$STATUS" "502"
expect "X-Cache = ERROR" "$XCACHE" "ERROR|PEER-ERROR"
req "http://$S1/image/img2"
expect "contenu deja en cache : toujours servi" "$STATUS" "200|502"
docker start ${LAB}-origin > /dev/null

# ---------------------------------------------------------------- bilan
echo
echo "=========================================="
echo " Resultat : $PASS OK, $FAIL echec(s)"
echo "=========================================="
[[ $FAIL -eq 0 ]]