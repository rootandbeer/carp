# Bitb – per-user ephemeral noVNC/Firefox

Each visitor gets their own isolated Docker container (noVNC + Firefox) behind a single URL. Routing is by session cookie; no per-container ports or subdomains.

## Setup

1. Edit `.env`: `WEBSITE_URL`, `WEBSITE_TITLE`, `WEBSITE_FAVICON` (filename in `./icons`, e.g. `favicon.png`).
2. Add favicons to `./icons` (optional).
3. Ensure `./keylogs` exists (e.g. `mkdir -p keylogs`).

## Run

Stop any existing container using port 80 (e.g. a legacy single `firefox` service), then:

```bash
docker compose build
docker compose up -d
```

App is served at **http://\<host\>:80**. With Docker 29+, use Traefik 3.6+ (the gateway image uses v3.6.1). Send that address to users; each gets a dedicated container and keylog file.

## Keylogs

Keystrokes are written per session under `./keylogs/` as **\<session_id\>.txt** (one file per user container). No shared `keylog.txt`; each container has its own bind-mounted file.

## Admin dashboard

- **Bind**: `ADMIN_BIND` Set `ADMIN_BIND=0.0.0.0` in `.env` to allow external access.
- **Port**: Admin is on port **9080**. When using external access, open **http://\<host\>:9080/admin**.
- With `ADMIN_BIND=127.0.0.1`, access from the host only via port forward or from inside the gateway container, e.g.:
  ```bash
  docker exec -it bitb-gateway curl -s http://127.0.0.1:9080/admin
  ```
 
**Endpoints:**

- **GET /admin** – HTML list: session_id, container_name, created_time, last_seen, View link, Keylog link, Kill button.
- **GET /admin/view/\<session\>/\<path\>** – Reverse proxy to that session’s container (strip `/admin/view/<session>` before forwarding). Supports HTTP and WebSocket (noVNC).
- **GET /admin/keylog/\<session\>** – Serve the keylog file for that session (plain text).
- **POST /admin/kill/\<session\>** – Stop and remove the container.

Admin has no built-in auth; restrict access (firewall, reverse proxy, or bind to host `127.0.0.1` only) when exposing externally.
