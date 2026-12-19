"""Server-side storage for API keys entered through the trusted QA dashboard.

Keys live only in the server's artifacts tree, one file per environment variable name. They are
never returned by the HTTP API, never put on a child process command line, and only injected into
the model-driver environment of a launched play process. A saved key overrides the environment
value for WebUI launches; clearing it falls back to the server environment.
"""

from __future__ import annotations

import os
import secrets
import threading
from pathlib import Path

from vibqa.config import AppConfig
from vibqa.play.chat_driver import validate_chat_api_key_env

_KEY_LIMIT = 4096
_LOCK = threading.RLock()


def clean_api_key(value: str) -> str:
    """Trim surrounding whitespace and enforce the bearer-token alphabet the driver accepts."""
    key = value.strip()
    if not key or len(key) > _KEY_LIMIT or any(not 33 <= ord(c) <= 126 for c in key):
        raise ValueError("API key must be 1-4096 printable ASCII characters with no spaces")
    return key


def _key_dir(cfg: AppConfig) -> Path:
    return cfg.artifacts_root / "secrets" / "play_keys"


def key_path(cfg: AppConfig, env_name: str) -> Path:
    validate_chat_api_key_env(env_name)
    if not env_name:
        raise ValueError("API key environment variable name is empty")
    return _key_dir(cfg) / f"{env_name}.key"


def load_key(cfg: AppConfig, env_name: str) -> str | None:
    """Return a stored key, or None when it is missing, unreadable, or invalid."""
    try:
        path = key_path(cfg, env_name)
    except ValueError:
        return None
    with _LOCK:
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError:
            return None
    try:
        return clean_api_key(raw)
    except ValueError:
        return None


def save_key(cfg: AppConfig, env_name: str, value: str) -> None:
    """Atomically store one key with owner-only permissions where the platform supports them."""
    key = clean_api_key(value)
    path = key_path(cfg, env_name)
    with _LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(path.parent, 0o700)
        except OSError:
            pass
        tmp = path.with_name(f"{path.name}.{secrets.token_hex(16)}.tmp")
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
                    fh.write(key)
                    fh.flush()
                    os.fsync(fh.fileno())
            except BaseException:
                try:
                    tmp.unlink()
                except OSError:
                    pass
                raise
            os.replace(tmp, path)
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
        finally:
            try:
                tmp.unlink()
            except OSError:
                pass


def clear_key(cfg: AppConfig, env_name: str) -> None:
    """Remove a saved key. Missing files are already cleared."""
    path = key_path(cfg, env_name)
    with _LOCK:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
