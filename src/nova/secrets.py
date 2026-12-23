"""API key storage via Windows Credential Manager (keyring) with a local fallback."""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from typing import Any, Callable

from nova.paths import secrets_fallback_path

logger = logging.getLogger("nova.secrets")

SERVICE_NAME = "NovaAssistant"
KEYRING_TIMEOUT_SEC = 1.5
KNOWN_KEYS = (
    "openai_api_key",
    "grok_api_key",
    "anthropic_api_key",
    "cloud_stt_api_key",
)


def _call_with_timeout(fn: Callable[[], Any], timeout: float = KEYRING_TIMEOUT_SEC) -> Any:
    """Run a potentially blocking credential call without hanging the app."""
    box: dict[str, Any] = {}

    def runner() -> None:
        try:
            box["value"] = fn()
        except Exception as exc:  # noqa: BLE001
            box["error"] = exc

    thread = threading.Thread(target=runner, daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        raise TimeoutError("Credential store timed out")
    if "error" in box:
        raise box["error"]
    return box.get("value")


class SecretStore:
    """Store secrets in the OS credential locker, falling back to a user-only file."""

    def __init__(self, fallback_path: Path | None = None) -> None:
        self.fallback_path = Path(fallback_path) if fallback_path else secrets_fallback_path()
        self._keyring = None
        if os.environ.get("NOVA_DISABLE_KEYRING") == "1":
            return
        try:
            import keyring  # type: ignore

            self._keyring = keyring
        except Exception as exc:  # pragma: no cover - import failure is rare
            logger.warning("keyring unavailable (%s); using local fallback store", exc)

    def get(self, name: str) -> str | None:
        env_name = f"NOVA_{name.upper()}"
        env_val = os.environ.get(env_name)
        if env_val:
            return env_val
        if self._keyring is not None:
            try:
                value = _call_with_timeout(lambda: self._keyring.get_password(SERVICE_NAME, name))
                if value:
                    return value
            except Exception as exc:
                logger.warning("Credential Manager read failed for %s: %s", name, exc)
        return self._fallback_read().get(name)

    def set(self, name: str, value: str | None) -> None:
        if not value:
            self.delete(name)
            return
        stored = False
        if self._keyring is not None:
            try:
                _call_with_timeout(lambda: self._keyring.set_password(SERVICE_NAME, name, value))
                stored = True
            except Exception as exc:
                logger.warning("Credential Manager write failed for %s: %s", name, exc)
        data = self._fallback_read()
        if stored:
            data.pop(name, None)
        else:
            data[name] = value
        self._fallback_write(data)

    def delete(self, name: str) -> None:
        if self._keyring is not None:
            try:
                _call_with_timeout(lambda: self._keyring.delete_password(SERVICE_NAME, name))
            except Exception:
                pass
        data = self._fallback_read()
        if name in data:
            data.pop(name, None)
            self._fallback_write(data)

    def has(self, name: str) -> bool:
        return bool(self.get(name))

    def _fallback_read(self) -> dict[str, str]:
        if not self.fallback_path.exists():
            return {}
        try:
            raw = json.loads(self.fallback_path.read_text(encoding="utf-8"))
            return {str(k): str(v) for k, v in raw.items() if v}
        except (OSError, json.JSONDecodeError):
            return {}

    def _fallback_write(self, data: dict[str, str]) -> None:
        self.fallback_path.parent.mkdir(parents=True, exist_ok=True)
        if not data:
            if self.fallback_path.exists():
                self.fallback_path.unlink()
            return
        tmp = self.fallback_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.fallback_path)
