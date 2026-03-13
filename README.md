# Catch and Release Phramework – per-user ephemeral noVNC/Firefox with multi-campaign support

Each visitor gets their own isolated Docker container (noVNC + Firefox) behind a dedicated campaign port. Routing is by session cookie; no per-container ports or subdomains. Multiple campaigns can run simultaneously, each on its own port (e.g. bank1 → `:80`, bank2 → `:81`).

## Setup

1. Make sure required directories are present, if not create directories:
   ```bash
   mkdir -p keylogs config icons
   ```
2. (Optional) Add favicons to `./icons` — selectable per campaign in the Admin UI.

## Run

```bash
docker compose build
docker compose up -d
```

Ports 80–99 are all exposed.

Admin UI is at **http://\<host\>:9080/admin**.

## Admin UI

Access at **http://\<host\>:9080/admin** (set `ADMIN_BIND=127.0.0.1` in `.env`, if you don't want it externally accessible. `0.0.0.0` is default.).

**Tabs:**

| Tab | Description |
|-----|-------------|
| **Sessions** | Live sessions table with last-seen, per-session View/Keylog/Kill, and bulk actions |
| **Campaigns** | CRUD for campaigns — add/edit/delete, copyable entry links |
| **Settings** | Port range validation, idle timeout, max sessions, optional admin password |
| **Health** | Docker status, running container count, keylog disk usage |

**Bulk actions (Sessions tab):**

- **Export All Keylogs (ZIP)** – downloads all keylog files as `keylogs.zip`
- **Kill Selected** – kill checked sessions
- **Kill All** – stop and remove all running user containers
- **Kill Idle** – kill sessions idle longer than the configured timeout

## Campaigns

Configure campaigns in the Admin UI (Campaigns tab). Each campaign requires:

- **ID** – slug used internally (e.g. `bank1`)
- **Name** – display name in Admin
- **Port** – which port victims visit (e.g. `80`, `81`); must be in range 80–99
- **Target URL** – the site loaded inside Firefox (e.g. `https://login.example.com`)
- **Page Title** – browser tab title shown to the victim
- **Favicon** – file from `./icons` (optional)

The Admin UI shows a copyable **entry link** per campaign (e.g. `http://host:81`) for use in phishing emails.

Adding or editing a campaign instantly regenerates the Traefik routing config — no restart needed.

## Keylogs

Keystrokes are written per session under `./keylogs/<session_id>.txt`. Each user container has its own bind-mounted file. Download individually from the Sessions tab or bulk-export as ZIP from Admin UI.

## Last Seen / Idle Detection

Each user container sends a heartbeat to the gateway every 30 seconds (`POST /heartbeat?session=<id>`). The Sessions table shows "X min ago" for last activity. **Kill Idle** uses the idle timeout from Settings (default: 60 minutes).

## Settings

| Setting | Default | Description |
|---------|---------|-------------|
| Port range min/max | 80 / 99 | Validates campaign port input (structural ports 80-99 are pre-exposed) |
| Max sessions | 0 (unlimited) | Refuse new sessions when limit is reached |
| Idle timeout | 60 min | Threshold for Kill Idle |
| Admin password | (none) | Enables HTTP Basic auth on all /admin routes when set |

## Audit Log

All admin actions (kill, campaign changes, settings updates, export) are appended to `./config/admin_audit.log` with UTC timestamps.

## Conference Presentation

Generate a PowerPoint for conference talks:

```bash
python3 -m venv .venv-presentation
.venv-presentation/bin/pip install -r requirements-presentation.txt
.venv-presentation/bin/python generate_presentation.py
```

Output: `carp_conference_talk.pptx`. Uses brand colors and images from `./website/` (see `website/brand.json`).

## Port range and Traefik

Ports 80–99 are pre-defined as Traefik entrypoints (`web80`–`web99`) in `gateway/traefik.yml` and exposed in `docker-compose.yml` as `80-99:80-99`. The allowed port range in Settings validates input only — to use ports outside 80–99, you must also update `traefik.yml` and `docker-compose.yml` and rebuild.
