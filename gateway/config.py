"""Config I/O: settings, campaigns, last_seen, audit log under CONFIG_DIR."""
import json
import os
from datetime import datetime, timezone
from typing import Any

CONFIG_DIR = os.environ.get("CONFIG_DIR", "/config")

SETTINGS_FILE = os.path.join(CONFIG_DIR, "settings.json")
CAMPAIGNS_FILE = os.path.join(CONFIG_DIR, "campaigns.json")
LAST_SEEN_FILE = os.path.join(CONFIG_DIR, "last_seen.json")
AUDIT_LOG_FILE = os.path.join(CONFIG_DIR, "admin_audit.log")

DEFAULT_SETTINGS: dict[str, Any] = {
    "idle_timeout_minutes": 60,
    "max_sessions": 0,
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


def load_last_seen() -> dict[str, float]:
    """Return {session_id: unix_timestamp}. File stores ISO strings."""
    raw = _read_json(LAST_SEEN_FILE, {})
    out: dict[str, float] = {}
    for k, v in raw.items():
        try:
            out[k] = datetime.fromisoformat(v).timestamp()
        except (ValueError, TypeError):
            pass
    return out


def save_last_seen(data: dict[str, float]) -> None:
    """Persist {session_id: unix_timestamp} as ISO strings."""
    serialized = {
        k: datetime.fromtimestamp(v, timezone.utc).isoformat()
        for k, v in data.items()
    }
    _write_json(LAST_SEEN_FILE, serialized)


def append_audit(action: str) -> None:
    _ensure_config_dir()
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        with open(AUDIT_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {action}\n")
    except OSError:
        pass
