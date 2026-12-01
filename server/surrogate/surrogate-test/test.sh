#!/usr/bin/env bash
# Tests automatiques du CDN : 1 origin + 2 clusters (paris: s1-s3, lyon: s4-s6)
# Topologie : cdn-test.clab.yml  |  Usage : ./test.sh
# NB : le test "origin en panne" est le dernier (l'origin perd ses images au redemarrage).

set -f   # pas d'expansion de [..] dans les adresses IPv6 non quotees

LAB=clab-cdn-test
C="docker exec ${LAB}-client"

ORIGIN="[2001:db8::5]:8000"
S1="[2001:db8:1::2]:8000"; S2="[2001:db8:1::3]:8000"; S3="[2001:db8:1::4]:8000"
S4="[2001:db8:2::2]:8000"; S5="[2001:db8:2::3]:8000"; S6="[2001:db8:2::4]:8000"
PARIS="$S1 $S2 $S3"
LYON="$S4 $S5 $S6"
ALL="$PARIS $LYON"

PASS=0
FAIL=0
STATUS=""; XCACHE=""; XOWNER=""; XCLUSTER=""; XSURR=""

# req <args curl...> : une requete GET, remplit STATUS, XCACHE, XOWNER, XCLUSTER, XSURR
req() {
  local out
  out=$($C curl -g -s -m 15 -o /dev/null -D - "$@" | tr -d '\r')
  STATUS=$(echo "$out"   | head -1 | awk '{print $2}')
  XCACHE=$(echo "$out"   | grep -i '^x-cache:'     | awk '{print $2}')
  XOWNER=$(echo "$out"   | grep -i '^x-owner:'     | awk '{print $2}')
  XCLUSTER=$(echo "$out" | grep -i '^x-cluster:'   | awk '{print $2}')
  XSURR=$(echo "$out"    | grep -i '^x-surrogate:' | awk '{print $2}')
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

expect_equal() {
  if [[ "$2" == "$3" ]]; then
    echo "  [OK]   $1  (obtenu: $2)"
    PASS=$((PASS+1))
  else
    echo "  [FAIL] $1  (obtenu: '$2', attendu: $3)"
    FAIL=$((FAIL+1))
  fi
}

section() { echo; echo "=== $1 ==="; }

md5_of()   { $C sh -c "curl -g -s -m 15 '$1' | md5sum | cut -d' ' -f1"; }
md5_file() { $C sh -c "md5sum $1 | cut -d' ' -f1"; }

upload() {  # upload <nom> <fichier dans le client> -> code HTTP
  $C curl -g -s -m 15 -o /dev/null -w '%{http_code}' -X POST \
    -F "file=@$2;type=image/jpeg" "http://$ORIGIN/image/$1"
}

purge_nodes() {  # purge_nodes <chemin sans slash initial> <surrogates...> -> nb de copies supprimees
  local path=$1 n=0 r s
  shift
  for s in "$@"; do
    r=$($C curl -g -s -m 10 -X DELETE "http://$s/purge/$path" | grep -c '"found":true')
    n=$((n+r))
  done
  echo "$n"
}

owner_cluster() {
  case "$1" in
    s1|s2|s3) echo paris ;;
    s4|s5|s6) echo lyon ;;
    *) echo other ;;
  esac
}

wait_up() {  # wait_up <surrogate> : attend une reponse HTTP (404 de /image/ready = OK, jamais mis en cache)
  for i in $(seq 1 30); do
    req "http://$1/image/ready"
    [[ -n "$STATUS" ]] && return 0
    sleep 1
  done
  return 1
}

# ================================================================ preparation
section "Preparation"
echo "  attente du demarrage des services..."
for i in $(seq 1 30); do
  req "http://$ORIGIN/image"; [[ -n "$STATUS" ]] && break
  sleep 1
done
expect "origin joignable en IPv6" "$STATUS" "200"
for s in $ALL; do wait_up "$s"; expect "surrogate $s joignable" "$([[ -n $STATUS ]] && echo up)" "up"; done

for n in s1 s2 s3 s4 s5 s6; do
  expect "hostname de $n" "$(docker exec ${LAB}-$n hostname)" "$n"
done

$C sh -c 'mkdir -p /data
for n in a b c; do head -c 200000 /dev/urandom > /data/$n.jpg; done
head -c 500000 /dev/urandom > /data/huge.jpg
head -c 3000 /dev/urandom > /data/v1.jpg
head -c 4000 /dev/urandom > /data/v2.jpg'

expect "upload cat (v1)" "$(upload cat /data/v1.jpg)" "201"
for n in a b c huge; do upload "e$n" "/data/$n.jpg" > /dev/null; done
for i in $(seq 1 20); do upload "img$i" /data/v1.jpg > /dev/null; done

# ================================================================ origin
section "Origin directement"
req "http://$ORIGIN/image/cat";      expect "GET image existante" "$STATUS" "200"
req "http://$ORIGIN/image/nope";     expect "GET image inexistante -> 404" "$STATUS" "404"
req "http://$ORIGIN/image/bad.name"; expect "nom invalide -> 400" "$STATUS" "400"

# ================================================================ methodes
section "Surrogate en lecture seule"
req -X POST "http://$S1/image/cat";   expect "POST -> 405" "$STATUS" "405"
req -X DELETE "http://$S1/image/cat"; expect "DELETE (hors /purge) -> 405" "$STATUS" "405"

# ================================================================ clusters : appartenance
section "Clusters : appartenance"
for s in $PARIS; do req "http://$s/image/ready"; expect "X-Cluster de $s" "$XCLUSTER" "paris"; done
for s in $LYON;  do req "http://$s/image/ready"; expect "X-Cluster de $s" "$XCLUSTER" "lyon";  done

# ================================================================ MISS / HIT
section "MISS puis HIT (cluster paris)"
req "http://$S1/image/cat"; expect "1ere requete" "$XCACHE" "MISS|PEER-MISS"
req "http://$S1/image/cat"; expect "2eme requete" "$XCACHE" "HIT|PEER-HIT"
expect "contenu identique a l'original" "$(md5_of http://$S1/image/cat)" "$(md5_file /data/v1.jpg)"

# ================================================================ owner coherent
section "Coherence du proprietaire (dans un cluster)"
req "http://$S1/image/cat"; o1=$XOWNER
req "http://$S2/image/cat"; o2=$XOWNER
req "http://$S3/image/cat"; o3=$XOWNER
expect_equal "X-Owner identique s1/s2" "$o2" "$o1"
expect_equal "X-Owner identique s1/s3" "$o3" "$o1"
expect "le proprietaire est dans paris" "$(owner_cluster $o1)" "paris"
req "http://$S2/image/cat"; expect "HIT depuis un autre surrogate" "$XCACHE" "HIT|PEER-HIT"

# ================================================================ repartition
section "Repartition (20 images, cluster paris)"
OWNED_S2=""
declare -A COUNT
for i in $(seq 1 20); do
  req "http://$S1/image/img$i"
  COUNT[$XOWNER]=$(( ${COUNT[$XOWNER]:-0} + 1 ))
  if [[ "$XOWNER" == "s2" && -z "$OWNED_S2" ]]; then OWNED_S2="img$i"; fi
  expect "X-Owner = s3 lui-meme" "$XOWNER" "s3"
  expect "X-Owner indique toujours s2" "$XOWNER" "s2"
done
for k in "${!COUNT[@]}"; do echo "     $k -> ${COUNT[$k]} images"; done
expect "au moins 2 proprietaires differents" "${#COUNT[@]}" "[2-3]"
expect "une image appartenant a s2 trouvee" "$([[ -n $OWNED_S2 ]] && echo yes)" "yes"

# ================================================================ erreurs
section "Pas de cache des erreurs"
req "http://$S1/image/nope"; first=$STATUS
req "http://$S1/image/nope"
expect "404 au 1er appel" "$first" "404"
expect "404 au 2eme appel" "$STATUS" "404"
expect "jamais HIT sur une 404" "$XCACHE" "MISS|PEER-MISS"

# ================================================================ query string
section "Query string"
req "http://$S1/image/img1?v=1"; expect "?v=1 premiere fois" "$XCACHE" "MISS|PEER-MISS"
req "http://$S1/image/img1?v=1"; expect "?v=1 deuxieme fois" "$XCACHE" "HIT|PEER-HIT"
req "http://$S1/image/img1?v=2"; expect "?v=2 est une autre entree" "$XCACHE" "MISS|PEER-MISS"

# ================================================================ anti boucle
section "Anti-boucle (X-Internal)"
req -H "X-Internal: 1" "http://$S3/image/$OWNED_S2"
expect "s3 sert en local (pas de relais)" "$XCACHE" "MISS|HIT"
expect_equal "X-Owner = s3 lui-meme" "$XOWNER" "http://$S3"

# ================================================================ clusters : independance
section "Clusters : caches independants"
upload shared /data/v1.jpg > /dev/null
req "http://$S1/image/shared"; expect "paris : 1ere requete" "$XCACHE" "MISS|PEER-MISS"; op1=$XOWNER
req "http://$S4/image/shared"; expect "lyon : 1ere requete (cache independant de paris)" "$XCACHE" "MISS|PEER-MISS"; ol1=$XOWNER
expect "proprietaire vu de s1 dans paris" "$(owner_cluster $op1)" "paris"
expect "proprietaire vu de s4 dans lyon"  "$(owner_cluster $ol1)" "lyon"
req "http://$S2/image/shared"; expect_equal "paris : X-Owner identique depuis s2" "$XOWNER" "$op1"
req "http://$S5/image/shared"; expect_equal "lyon : X-Owner identique depuis s5" "$XOWNER" "$ol1"
req "http://$S6/image/shared"; expect "lyon : 2eme requete = HIT" "$XCACHE" "HIT|PEER-HIT"

# ================================================================ LRU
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

# ================================================================ purge
section "Purge : modification / suppression"
md5_v1=$(md5_file /data/v1.jpg); md5_v2=$(md5_file /data/v2.jpg)
req "http://$S1/image/cat"
upload cat /data/v2.jpg > /dev/null
expect "avant purge : ancienne version (normal sans TTL)" "$(md5_of http://$S1/image/cat)" "$md5_v1"
expect "purge : 1 seule copie supprimee dans paris (le proprietaire)" "$(purge_nodes image/cat $PARIS)" "1"
expect "apres purge : nouvelle version" "$(md5_of http://$S1/image/cat)" "$md5_v2"

$C curl -g -s -m 10 -o /dev/null -X DELETE "http://$ORIGIN/image/cat"
req "http://$S1/image/cat"; expect "image supprimee de l'origin mais encore servie (cache)" "$STATUS" "200"
purge_nodes image/cat $PARIS > /dev/null
req "http://$S1/image/cat"; expect "apres purge : 404" "$STATUS" "404"

section "Purge : la liste /image"
$C curl -g -s -m 10 "http://$S1/image" > /dev/null
upload brandnew /data/v1.jpg > /dev/null
before=$($C sh -c "curl -g -s -m 10 'http://$S1/image' | grep -c brandnew")
expect "liste en cache : brandnew absente" "$before" "0"
purge_nodes image $ALL > /dev/null
after=$($C sh -c "curl -g -s -m 10 'http://$S1/image' | grep -c brandnew")
expect "apres purge : brandnew presente" "$after" "1"

# ================================================================ purge par cluster
section "Clusters : la purge doit viser TOUS les clusters"
upload pc /data/v1.jpg > /dev/null
req "http://$S1/image/pc"; req "http://$S4/image/pc"        # met en cache dans les 2 clusters
upload pc /data/v2.jpg > /dev/null
purge_nodes image/pc $PARIS > /dev/null
expect "paris purge : nouvelle version" "$(md5_of http://$S1/image/pc)" "$md5_v2"
expect "lyon pas purge : ancienne version" "$(md5_of http://$S4/image/pc)" "$md5_v1"
expect "purge lyon : 1 copie supprimee" "$(purge_nodes image/pc $LYON)" "1"
expect "lyon purge : nouvelle version" "$(md5_of http://$S4/image/pc)" "$md5_v2"

# ================================================================ FALLBACK
section "Panne d'un pair (s2 arrete, cluster paris)"
docker stop ${LAB}-s2 > /dev/null
req "http://$S1/image/$OWNED_S2"
expect "s1 se replie sur l'origin" "$XCACHE" "FALLBACK"
expect_equal "X-Owner indique toujours s2" "$XOWNER" "http://$S2"
expect "contenu servi malgre la panne" "$STATUS" "200"
req "http://$S1/image/$OWNED_S2"; expect "copie gardee par s1 : HIT" "$XCACHE" "HIT"
req "http://$S4/image/$OWNED_S2"
expect "le cluster lyon n'est pas affecte" "$XCACHE" "MISS|HIT|PEER-MISS|PEER-HIT"
docker start ${LAB}-s2 > /dev/null
echo "  attente du redemarrage de s2..."
wait_up "$S2"
req "http://$S3/image/$OWNED_S2"
expect "s2 de retour : s3 repasse par s2" "$XCACHE" "PEER-MISS"

# ================================================================ origin down
section "Origin en panne (dernier test)"
docker stop ${LAB}-origin > /dev/null
req "http://$S1/image/jamais-vue"
expect "502 si origin injoignable" "$STATUS" "502"
expect "X-Cache = ERROR" "$XCACHE" "ERROR|PEER-ERROR"
req "http://$S1/image/img2"
expect "contenu deja en cache : toujours servi" "$STATUS" "200|502"
docker start ${LAB}-origin > /dev/null

# ================================================================ bilan
echo
echo "=========================================="
echo " Resultat : $PASS OK, $FAIL echec(s)"
echo "=========================================="
[[ $FAIL -eq 0 ]]