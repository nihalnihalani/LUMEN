# LUMEN Edge backend — container image for Alibaba Cloud Function Compute (3.0)
# Build from the REPO ROOT:  docker build -f deploy/Dockerfile -t lumen-edge .
#
# FC custom-container "web server" mode: the app listens on $PORT (default 9000)
# and FC routes the HTTP trigger to it. The cloud deployment only needs the
# Qwen Cloud (DashScope) + OSS path — no local model is bundled.
FROM python:3.10-slim

# lightgbm needs libgomp at runtime.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt /app/requirements.txt
# --timeout/--retries make the build resilient to slow PyPI mirrors.
RUN pip install --no-cache-dir --timeout=300 --retries=10 -r /app/requirements.txt

COPY backend /app/backend
COPY data /app/data

ENV PYTHONUNBUFFERED=1 \
    PORT=9000 \
    BACKEND_HOST=0.0.0.0 \
    BACKEND_PORT=9000

WORKDIR /app/backend
EXPOSE 9000
# Single worker keeps SSE streaming simple; FC scales by adding instances.
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT}"]
