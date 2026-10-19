sed -i 's/^LOCAL_TESTING = True$/LOCAL_TESTING = False/' server/config.py

docker build --target origin    -t cdn-origin    .
docker build --target surrogate -t cdn-surrogate .
docker build --target consumer  -t cdn-consumer  .
docker build --target producer  -t cdn-producer  .

sed -i 's/^LOCAL_TESTING = False$/LOCAL_TESTING = True/' server/config.py
