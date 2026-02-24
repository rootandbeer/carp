# Gateway: Traefik + Python bootstrap/admin app
FROM python:3.14.3-slim-trixie

# Install Traefik (single static binary)
ARG TRAEFIK_VERSION=v3.6.1
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && curl -sSL "https://github.com/traefik/traefik/releases/download/${TRAEFIK_VERSION}/traefik_${TRAEFIK_VERSION}_linux_amd64.tar.gz" | tar -xz -C /usr/local/bin traefik \
    && chmod +x /usr/local/bin/traefik \
    && apt-get purge -y curl && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

# Bootstrap on 8080, admin on 9080 (bind from env)
ENV ADMIN_BIND=0.0.0.0
ENV ADMIN_PORT=9080
ENV BOOTSTRAP_PORT=8080
ENV CONFIG_DIR=/config

EXPOSE 80-99 8080 9080

# Wait for bootstrap port so Traefik does not return 502 on first request
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${BOOTSTRAP_PORT} & uvicorn app:app --host ${ADMIN_BIND} --port ${ADMIN_PORT} & python3 /app/wait_for_bootstrap.py ${BOOTSTRAP_PORT}; exec traefik --configFile=/app/traefik.yml"]
