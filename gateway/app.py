"""
Gateway app: bootstrap (create container, set cookie, redirect) on port 8080;
admin (list, view proxy, kill) on port 9080 with configurable bind.
"""
import asyncio
import os
import re
import secrets
import time
from html import escape as html_escape
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Optional

import docker
from fastapi import FastAPI, Request, Response, WebSocket
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
import httpx

# --- Config ---
BOOTSTRAP_PORT = int(os.environ.get("BOOTSTRAP_PORT", "8080"))
ADMIN_PORT = int(os.environ.get("ADMIN_PORT", "9080"))
ADMIN_BIND = os.environ.get("ADMIN_BIND", "127.0.0.1")
USER_IMAGE = os.environ.get("BITB_USER_IMAGE", "bitb-firefox:latest")
CONTAINER_PREFIX = "bitb-user-"
SESSION_COOKIE = "session"
KEYLOGS_MOUNT_DEST = "/keylogs"
ICONS_MOUNT_DEST = "/icons"

# --- Docker and host paths (set at startup) ---
docker_client: Optional[docker.DockerClient] = None
keylogs_host_path: Optional[str] = None
icons_host_path: Optional[str] = None
gateway_network_name: Optional[str] = None

# Pending session: reuse for no-cookie requests that arrive shortly after a create (avoids multiple containers for one load)
_pending_session: Optional[str] = None
_pending_ts: float = 0
PENDING_SESSION_TTL = 10.0
_create_lock: asyncio.Lock = asyncio.Lock()
_creating: bool = False  # True while a background create is in progress (avoids 502 on first request)

# Paths that must not trigger session creation when request has no cookie (subresources often sent without credentials).
NO_SESSION_SUBRESOURCE_PATHS = frozenset(p.lower() for p in ("site.webmanifest", "manifest.json", "favicon.ico", "favicon.svg", "apple-touch-icon.png", "robots.txt"))


def get_server_port(request: Request) -> int:
    server = request.scope.get("server")
    if server:
        return int(server[1])
    return 0


def is_bootstrap_request(request: Request) -> bool:
    return get_server_port(request) == BOOTSTRAP_PORT


def is_admin_request(request: Request) -> bool:
    return get_server_port(request) == ADMIN_PORT


def discover_host_paths_and_network() -> None:
    """Set keylogs_host_path, icons_host_path, gateway_network_name from self container inspect."""
    global keylogs_host_path, icons_host_path, gateway_network_name
    cid = os.environ.get("HOSTNAME")
    if not cid or not docker_client:
        return
    try:
        container = docker_client.containers.get(cid)
        for m in container.attrs.get("Mounts") or []:
            dest = m.get("Destination") or m.get("Type")
            if dest == KEYLOGS_MOUNT_DEST:
                keylogs_host_path = m.get("Source")
            elif dest == ICONS_MOUNT_DEST:
                icons_host_path = m.get("Source")
        nets = container.attrs.get("NetworkSettings", {}).get("Networks") or {}
        if nets:
            gateway_network_name = next(iter(nets.keys()))
    except Exception:
        pass


def get_session_from_cookie(cookie_header: Optional[str]) -> Optional[str]:
    if not cookie_header:
        return None
    for part in cookie_header.split(";"):
        part = part.strip()
        if part.startswith(f"{SESSION_COOKIE}="):
            val = part[len(SESSION_COOKIE) + 1 :].strip()
            if val and re.match(r"^[A-Za-z0-9_-]+$", val):
                return val
    return None


def container_exists_for_session(session: str) -> bool:
    if not docker_client:
        return False
    try:
        for c in docker_client.containers.list(filters={"label": f"bitb.session={session}"}):
            if c.status == "running":
                return True
    except Exception:
        pass
    return False


async def container_exists_for_session_retry(session: str, max_wait: float = 2.0) -> bool:
    """Check if container exists; if not, retry a few times to handle Traefik/Docker discovery delay on refresh."""
    for _ in range(4):  # 0s, 0.5s, 1s, 1.5s
        if container_exists_for_session(session):
            return True
        await asyncio.sleep(0.5)
    return False


def create_user_container(session: str) -> None:
    """Create a new user container with Traefik labels and keylog bind mount."""
    if not docker_client or not keylogs_host_path:
        raise RuntimeError("Docker or keylogs path not configured")
    keylog_file_host = f"{keylogs_host_path.rstrip('/')}/{session}.txt"
    # Ensure file exists (gateway has /keylogs mounted, so we can touch inside container)
    try:
        open(os.path.join(KEYLOGS_MOUNT_DEST, f"{session}.txt"), "a").close()
    except OSError:
        pass
    volumes = [f"{keylog_file_host}:/opt/bitb-keylogs/keylog.txt:rw"]
    if icons_host_path:
        volumes.append(f"{icons_host_path.rstrip('/')}:/opt/bitb-custom-icons:ro")
    env = {
        "APP_NAME": os.environ.get("WEBSITE_TITLE", ""),
        "FAVICON_FILENAME": os.environ.get("WEBSITE_FAVICON", ""),
        "FF_OPEN_URL": os.environ.get("WEBSITE_URL", ""),
        "FF_KIOSK": "1",
        "TITLE": os.environ.get("WEBSITE_TITLE", ""),
    }
    # Traefik: route when Cookie header contains session=<session>
    cookie_regex = f"session={re.escape(session)}"
    labels = {
        f"traefik.http.routers.user-{session}.rule": f'HeaderRegexp(`Cookie`, `{cookie_regex}`)',
        f"traefik.http.routers.user-{session}.priority": "10",
        f"traefik.http.routers.user-{session}.service": f"user-{session}",
        f"traefik.http.services.user-{session}.loadbalancer.server.port": "5800",
        "bitb.session": session,
    }
    docker_client.containers.run(
        image=USER_IMAGE,
        name=f"{CONTAINER_PREFIX}{session}",
        environment=env,
        labels=labels,
        volumes=volumes,
        network=gateway_network_name or "bitb_ephemeral_net",
        detach=True,
        remove=False,
        shm_size=2 * 1024 * 1024 * 1024,
    )


async def _create_container_background() -> None:
    """Run container creation in background so the first request can return immediately (avoids 502)."""
    global _pending_session, _pending_ts, _creating
    try:
        async with _create_lock:
            now = time.time()
            if _pending_session and (now - _pending_ts) < PENDING_SESSION_TTL:
                return
            session = secrets.token_urlsafe(16)
            await asyncio.to_thread(create_user_container, session)
            _pending_session = session
            _pending_ts = time.time()
    except Exception:
        pass
    finally:
        _creating = False


def _loading_page(url: str) -> Response:
    """Return 200 with HTML that auto-refreshes so user gets a fast response while container is created in background."""
    safe_url = html_escape(url, quote=True)
    html = f"""<!DOCTYPE html><html><head><meta http-equiv="refresh" content="3;url={safe_url}"/><title>Starting</title></head><body><p>Starting your session...</p><p><a href="{safe_url}">Continue</a></p></body></html>"""
    return Response(content=html, status_code=200, media_type="text/html")


def get_container_ip(session: str) -> Optional[str]:
    if not docker_client:
        return None
    try:
        for c in docker_client.containers.list(filters={"label": f"bitb.session={session}"}):
            if c.status == "running":
                nets = c.attrs.get("NetworkSettings", {}).get("Networks") or {}
                if gateway_network_name and gateway_network_name in nets:
                    return nets[gateway_network_name].get("IPAddress")
                if nets:
                    return next(iter(nets.values())).get("IPAddress")
    except Exception:
        pass
    return None


def list_user_containers() -> list[dict]:
    if not docker_client:
        return []
    out = []
    try:
        for c in docker_client.containers.list(filters={"label": "bitb.session"}):
            session = c.labels.get("bitb.session")
            if not session or c.status != "running":
                continue
            created = c.attrs.get("Created", "")[:19].replace("T", " ")
            out.append({
                "session_id": session,
                "container_name": c.name,
                "created_time": created,
                "last_seen": "—",
            })
    except Exception:
        pass
    return out


@asynccontextmanager
async def lifespan(app: FastAPI):
    global docker_client
    try:
        docker_client = docker.from_env()
        discover_host_paths_and_network()
    except Exception:
        docker_client = None
    yield
    if docker_client:
        docker_client.close()


app = FastAPI(lifespan=lifespan)


# --- Admin routes (must be registered before catch-all) ---
@app.get("/admin", response_class=HTMLResponse)
async def admin_list(request: Request):
    if not is_admin_request(request):
        return HTMLResponse("<p>Admin only on admin port.</p>", status_code=403)
    rows = list_user_containers()
    table_rows = "".join(
        f'<tr><td>{r["session_id"]}</td><td>{r["container_name"]}</td><td>{r["created_time"]}</td><td>{r["last_seen"]}</td>'
        f'<td><a href="/admin/view/{r["session_id"]}/">View</a></td>'
        f'<td><form method="post" action="/admin/kill/{r["session_id"]}" style="display:inline"><button type="submit">Kill</button></form></td></tr>'
        for r in rows
    )
    html = f"""<!DOCTYPE html><html><head><title>Admin</title></head><body>
<h1>User containers</h1>
<table border="1"><thead><tr><th>session_id</th><th>container_name</th><th>created_time</th><th>last_seen</th><th>View</th><th>Kill</th></tr></thead>
<tbody>{table_rows}</tbody></table>
</body></html>"""
    return HTMLResponse(html)


@app.api_route("/admin/view/{session}/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"])
async def admin_view_proxy(request: Request, session: str, path: str):
    if not is_admin_request(request):
        return Response(status_code=403)
    ip = get_container_ip(session)
    if not ip:
        return Response(content="Container not found", status_code=404)
    target_url = f"http://{ip}:5800/{path}"
    if request.url.query:
        target_url += "?" + request.url.query
    return await _proxy_http(request, target_url, ip)


# Hop-by-hop headers that should not be forwarded
HOP_HEADERS = frozenset(
    {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization", "te", "trailers", "transfer-encoding", "upgrade"}
)


async def _proxy_http(request: Request, target_url: str, ip: str) -> Response:
    headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP_HEADERS}
    headers["Host"] = f"{ip}:5800"
    try:
        async with httpx.AsyncClient() as client:
            req = client.build_request(
                request.method,
                target_url,
                headers=headers,
                content=await request.body(),
            )
            r = await client.send(req, stream=True)
            resp_headers = {k: v for k, v in r.headers.items() if k.lower() not in HOP_HEADERS}
            return StreamingResponse(
                r.aiter_bytes(),
                status_code=r.status_code,
                headers=resp_headers,
            )
    except Exception as e:
        return Response(content=str(e), status_code=502)


# WebSocket route for admin view (noVNC)
@app.websocket("/admin/view/{session}/{path:path}")
async def admin_view_websocket(websocket: WebSocket, session: str, path: str):
    await websocket.accept()
    ip = get_container_ip(session)
    if not ip:
        await websocket.close(code=1008)
        return
    target_ws = f"ws://{ip}:5800/{path}"
    try:
        async with httpx.AsyncClient() as client:
            async with client.connect_ws(target_ws) as target:
                async def forward_from_target():
                    try:
                        async for message in target.iter_text():
                            await websocket.send_text(message)
                    except Exception:
                        pass
                    try:
                        async for message in target.iter_bytes():
                            await websocket.send_bytes(message)
                    except Exception:
                        pass

                async def forward_to_target():
                    try:
                        while True:
                            data = await websocket.receive_text()
                            await target.send_text(data)
                    except Exception:
                        pass
                    try:
                        while True:
                            data = await websocket.receive_bytes()
                            await target.send_bytes(data)
                    except Exception:
                        pass

                import asyncio
                await asyncio.gather(
                    asyncio.create_task(forward_from_target()),
                    asyncio.create_task(forward_to_target()),
                )
    except Exception:
        await websocket.close(code=1011)


@app.post("/admin/kill/{session}")
async def admin_kill(request: Request, session: str):
    if not is_admin_request(request):
        return Response(status_code=403)
    if not docker_client:
        return Response(content="Docker not available", status_code=503)
    try:
        for c in docker_client.containers.list(filters={"label": f"bitb.session={session}"}):
            c.stop(timeout=5)
            c.remove()
            return RedirectResponse(url="/admin", status_code=303)
    except Exception as e:
        return Response(content=str(e), status_code=500)
    return Response(content="Container not found", status_code=404)


# --- Health: used by wait_for_bootstrap so Traefik starts only when app responds ---
@app.get("/health")
def health():
    return Response(status_code=200)


# --- Bootstrap: catch-all on port 8080 (registered last so /admin* match first) ---
@app.api_route("/{full_path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"])
async def bootstrap_or_fallback(request: Request, full_path: str):
    global _pending_session, _pending_ts, _creating
    if is_admin_request(request):
        from fastapi.responses import JSONResponse
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    cookie_header = request.headers.get("cookie")
    session = get_session_from_cookie(cookie_header)
    if session and await container_exists_for_session_retry(session):
        url = str(request.url.replace(path=request.scope.get("root_path", "") or "/"))
        return _cookie_then_redirect(session, url)
    # No session: do not create one for subresource paths (manifest, favicon, etc.) which often omit cookies.
    path_for_check = (full_path.split("?")[0].strip("/") or "").lower()
    if path_for_check in NO_SESSION_SUBRESOURCE_PATHS or any(path_for_check.endswith(p) for p in NO_SESSION_SUBRESOURCE_PATHS):
        from fastapi.responses import JSONResponse
        return JSONResponse(content={}, status_code=404)
    now = time.time()
    if _pending_session and (now - _pending_ts) < PENDING_SESSION_TTL:
        session = _pending_session
        url = str(request.url.replace(path=request.scope.get("root_path", "") or "/"))
        return _cookie_then_redirect(session, url)
    url = str(request.url.replace(path=request.scope.get("root_path", "") or "/"))
    if _creating:
        return _loading_page(url)
    _creating = True
    asyncio.create_task(_create_container_background())
    return _loading_page(url)


def _cookie_then_redirect(session: str, url: str) -> Response:
    """Return 200 with Set-Cookie and HTML that redirects. Browsers reliably store cookies set on 200, so refresh keeps the session."""
    safe_url = html_escape(url, quote=True)
    html = f"""<!DOCTYPE html><html><head><meta http-equiv="refresh" content="0;url={safe_url}"/><script>window.location.href={repr(url)};</script></head><body>Redirecting...</body></html>"""
    response = Response(content=html, status_code=200, media_type="text/html")
    response.set_cookie(
        key=SESSION_COOKIE, value=session, path="/", httponly=True,
        max_age=31536000, samesite="lax"
    )
    return response


