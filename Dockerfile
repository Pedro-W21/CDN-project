# One Dockerfile for every CDN node. Pick the role with --target:
#   docker build --target origin    -t cdn-origin    .
#   docker build --target surrogate -t cdn-surrogate .
#   docker build --target consumer  -t cdn-consumer  .
#   docker build --target producer  -t cdn-producer  .

# Shared by every role: Python, the dependencies and config.py
FROM python:3.13-slim AS base
RUN apt-get update && apt-get install -y --no-install-recommends curl iproute2 \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir fastapi "uvicorn[standard]" httpx python-multipart requests pillow
WORKDIR /app
COPY server/config.py .

FROM base AS origin
COPY server/images ./images
COPY server/origin.py .
CMD ["python", "origin.py"]

FROM base AS surrogate
COPY surrogate/surrogate-test/surrogate.py .
CMD ["python", "surrogate.py"]

FROM base AS consumer
COPY client/consumer/consumer.py .
CMD ["python", "consumer.py"]

FROM base AS producer
COPY client/producer/producer.py .
CMD ["python", "producer.py"]
