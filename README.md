# Catch&Release Phramework (C.A.R.P.)
Made by [www.rootandbeer.com](https://www.rootandbeer.com)

![GitHub Release](https://img.shields.io/github/v/release/rootandbeer/carp) ![GitHub Release Date](https://img.shields.io/github/release-date/rootandbeer/carp)

> **Disclaimer:** This tool is intended for authorized security testing, red team engagements, and educational purposes only. Unauthorized use of this tool against systems you do not own or have explicit permission to test is illegal. The authors are not responsible for any misuse or damage caused by this tool.

C.A.R.P. is a browser-in-the-browser phishing framework for session hijacking and MFA bypass.

The victim isn't looking at a cloned page. They're on the **real website**, inside a Firefox browser that you control. They type their password, complete their MFA challenge, and get a valid authenticated session. The difference is that the browser is running inside a Docker container on your machine. You get everything: keystrokes in real time, the full Firefox cookie database copied every 30 seconds, and on-demand screenshots. Once they've logged in and passed MFA, you export their session cookies and walk right in. MFA is already done. The session is yours.

There's nothing to detect on the victim's end. No fake page, no weird URL, no missing images. They're interacting with the real site the entire time. C.A.R.P. just happens to be sitting behind it, logging everything and copying cookies out of the browser as they go.

## How it works

You set up campaigns in the Admin UI. Each campaign gets a port (80-99), a target URL, and optional branding (page title, favicon). When someone hits that port, the gateway spins up a dedicated Firefox/noVNC container for them and drops them into it. Traefik handles the routing by session cookie so you don't need a port per container.

While the victim is using the browser, C.A.R.P. captures three things:

- **Keystrokes** - logged in real time by an X11 keylogger running inside the container
- **Cookies** - Firefox's cookie database is copied out of the container every 30 seconds. You can view them in the Admin UI or export in Netscape format to use with curl or import into your own browser
- **Screenshots** - click the button in the Sessions tab and get a PNG of what the victim is looking at right now

You can run multiple campaigns at once (bank on `:80`, webmail on `:81`, etc). Deploy on a local network with ARP + DNS spoofing to serve it up on the real domain.

## Overview

- **Gateway** - Traefik + FastAPI. Spins up per-session Firefox containers and serves the Admin UI.
- **Sessions** - one isolated container per visitor. Traefik routes by session cookie.
- **Campaigns** - ID, name, port, target URL, favicon. Changes apply immediately, no restart.
- **Keylogs** - X11 keylogger inside each container, writes to the session data directory.
- **Cookie extraction** - background process copies Firefox's cookies.sqlite every 30s. View in Admin UI or export as Netscape format.
- **Screenshots** - on-demand capture from the Sessions tab. Uses ImageMagick inside the container.
- **Admin UI** - `http://<host>:9080/admin`. Password is generated on first boot.

---

## How to run

### Prerequisites

- [Docker CE](https://www.kali.org/docs/containers/installing-docker-on-kali/#installing-docker-ce-on-kali-linux) (or any Docker-compatible environment)

After downloading Docker CE:

```bash
sudo systemctl enable docker
sudo usermod -aG docker $USER
```

Then reboot.

### Steps

1. Create the directory:
```bash
mkdir -p carp/icons carp/config carp/keylogs && cd carp
```

2. Download `docker-compose.yml` or copy this into `docker-compose.yml`:

```yaml
name: carp
services:
  firefox-image:
    image: rootandbeer/carp-firefox:latest
    restart: "no"
    entrypoint: ["/bin/sh", "-c", "exit 0"]

  gateway:
    depends_on:
      firefox-image:
        condition: service_completed_successfully
    image: rootandbeer/carp-gateway:latest
    container_name: carp-gateway
    ports:
      - "80-99:80-99"
      - "9080:9080"
    environment:
      - ADMIN_PORT=9080
      - BOOTSTRAP_PORT=8080
      - carp_USER_IMAGE=rootandbeer/carp-firefox:latest
      - CONFIG_DIR=/config
    volumes:
      - /var/run/docker.sock:/var/run/docker.sock
      - ./keylogs:/keylogs
      - ./icons:/icons:ro
      - ./config:/config
    networks:
      - carp_net
    restart: unless-stopped

networks:
  carp_net:
    name: carp_ephemeral_net
```

3. Start it:
   ```bash
   docker compose up -d
   ```

4. Get the admin password (generated on first boot):
   ```bash
   docker logs carp-gateway 2>&1 | grep "Password:"
   ```

5. Open the Admin UI at `http://<host>:9080/admin` (username: `admin`).

Ports 80-99 are for campaigns. Port 9080 is the Admin UI.

---

## Admin UI

Login with `admin` and the password from the logs. You can change or disable it in Settings.

| Tab | What's there |
|-----|-------------|
| **Sessions** | Active sessions with View, Keylog, Cookies, Screenshot, and Kill buttons. Bulk actions: Export All (ZIP), Kill Selected, Kill All, Kill Idle. |
| **Campaigns** | Add/edit/delete campaigns. Each one needs an ID, name, port (80-99), target URL, page title, and optional favicon from `./icons`. |
| **Settings** | Port range, idle timeout, max sessions, admin password. |
| **Health** | Docker status, container count, disk usage. |

Campaign changes take effect immediately. No restart needed.

## Session data

Each session writes to `./keylogs/<session_id>/`:

| File | What it is |
|------|------------|
| `keylog.txt` | Raw keystroke log. |
| `cookies.sqlite` | Firefox cookie database, updated every 30s. |
| `screenshot.png` | Last screenshot taken (overwritten each time). |

You can view keylogs and cookies per session in the Admin UI, export cookies in Netscape format, or download everything as a ZIP.

## Idle reaping

Containers heartbeat every 30s. Sessions that go idle past the timeout (default 60 min, configurable in Settings) get killed automatically. You can also kill idle sessions manually from the Sessions tab.

## Port range

Ports 80-99 are defined as Traefik entrypoints in `gateway/traefik.yml` and exposed in `docker-compose.yml`. The port range in Settings just validates campaign ports. If you need ports outside 80-99, edit `gateway/traefik.yml` and `docker-compose.yml` and rebuild.

---

## Building from source

```bash
git clone https://github.com/rootandbeer/carp.git && cd carp
mkdir -p keylogs config icons
docker compose build
docker compose up -d
```
