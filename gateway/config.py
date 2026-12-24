"""Config I/O: settings, campaigns under CONFIG_DIR."""
import hashlib
import hmac
import json
import os
import secrets
from typing import Any

CONFIG_DIR = os.environ.get("CONFIG_DIR", "/config")

SETTINGS_FILE = os.path.join(CONFIG_DIR, "settings.json")
CAMPAIGNS_FILE = os.path.join(CONFIG_DIR, "campaigns.json")
HEARTBEAT_SECRET_FILE = os.path.join(CONFIG_DIR, ".heartbeat_secret")

DEFAULT_SETTINGS: dict[str, Any] = {
    "idle_timeout_minutes": 60,
    "max_sessions": 25,
    "admin_password": "",
    "port_range_min": 80,
    "port_range_max": 99,
}


def _ensure_config_dir() -> None:
    os.makedirs(CONFIG_DIR, exist_ok=True)


def _read_json(path: str, default: Any) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write_json(path: str, data: Any) -> None:
    _ensure_config_dir()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def load_settings() -> dict[str, Any]:
    data = _read_json(SETTINGS_FILE, {})
    result = dict(DEFAULT_SETTINGS)
    result.update({k: v for k, v in data.items() if k in DEFAULT_SETTINGS})
    return result


def save_settings(settings: dict[str, Any]) -> None:
    _write_json(SETTINGS_FILE, settings)


def load_campaigns() -> list[dict[str, Any]]:
    return _read_json(CAMPAIGNS_FILE, [])


def save_campaigns(campaigns: list[dict[str, Any]]) -> None:
    _write_json(CAMPAIGNS_FILE, campaigns)


def settings_file_exists() -> bool:
    return os.path.isfile(SETTINGS_FILE)


_PBKDF2_ITERS = 100_000


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _PBKDF2_ITERS)
    return f"pbkdf2:sha256:{_PBKDF2_ITERS}:{salt.hex()}:{h.hex()}"


def verify_password(provided: str, stored: str) -> bool:
    if not stored:
        return False
    if stored.startswith("pbkdf2:"):
        parts = stored.split(":")
        if len(parts) != 5:
            return False
        algo, iters_s, salt_hex, hash_hex = parts[1], parts[2], parts[3], parts[4]
        h = hashlib.pbkdf2_hmac(algo, provided.encode(), bytes.fromhex(salt_hex), int(iters_s))
        return hmac.compare_digest(h.hex(), hash_hex)
    return hmac.compare_digest(provided.encode(), stored.encode())


def get_heartbeat_secret() -> str:
    try:
        with open(HEARTBEAT_SECRET_FILE, "r") as f:
            secret = f.read().strip()
            if secret:
                return secret
    except FileNotFoundError:
        pass
    secret = secrets.token_urlsafe(32)
    _ensure_config_dir()
    tmp = HEARTBEAT_SECRET_FILE + ".tmp"
    with open(tmp, "w") as f:
        f.write(secret)
    os.replace(tmp, HEARTBEAT_SECRET_FILE)
    with open(HEARTBEAT_SECRET_FILE, "r") as f:
        return f.read().strip()


