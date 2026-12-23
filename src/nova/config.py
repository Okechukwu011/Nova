"""Persistent Nova settings."""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

from nova.paths import config_path


DEFAULTS: dict[str, Any] = {
    "wake_phrase": "hey nova",
    "wake_enabled": True,
    "hotkey": "ctrl+shift+space",
    "push_to_talk": False,
    "push_to_talk_hotkey": "ctrl+shift+n",
    "owner_lock_enabled": True,
    "voiceprint_threshold": 0.90,
    "voiceprint_enrolled": False,
    "enrollment_complete": False,
    "vad_aggressiveness": 2,
    "silence_timeout_ms": 900,
    "max_command_seconds": 12.0,
    "stt_backend": "auto",
    "stt_model": "base",
    "stt_language": "en",
    "cloud_stt_base_url": "https://api.openai.com/v1",
    "cloud_stt_model": "whisper-1",
    "tts_backend": "auto",
    "tts_voice": "en-US-JennyNeural",
    "tts_rate": 0,
    "tts_volume": 1.0,
    "llm_provider": "ollama",
    "llm_model": "llama3.2",
    "openai_base_url": "https://api.openai.com/v1",
    "grok_base_url": "https://api.x.ai/v1",
    "anthropic_base_url": "https://api.anthropic.com",
    "ollama_base_url": "http://localhost:11434",
    "llm_temperature": 0.4,
    "llm_max_tokens": 512,
    "memory_turns": 12,
    "allow_shutdown": False,
    "allow_shell": False,
    "confirm_destructive": True,
    "launch_at_startup": False,
    "start_minimized": True,
    "overlay_enabled": True,
    "microphone_device": None,
    "sample_rate": 16000,
    "first_run": True,
}


@dataclass
class NovaConfig:
    wake_phrase: str = "hey nova"
    wake_enabled: bool = True
    hotkey: str = "ctrl+shift+space"
    push_to_talk: bool = False
    push_to_talk_hotkey: str = "ctrl+shift+n"
    owner_lock_enabled: bool = True
    voiceprint_threshold: float = 0.90
    voiceprint_enrolled: bool = False
    enrollment_complete: bool = False
    vad_aggressiveness: int = 2
    silence_timeout_ms: int = 900
    max_command_seconds: float = 12.0
    stt_backend: str = "auto"
    stt_model: str = "base"
    stt_language: str = "en"
    cloud_stt_base_url: str = "https://api.openai.com/v1"
    cloud_stt_model: str = "whisper-1"
    tts_backend: str = "auto"
    tts_voice: str = "en-US-JennyNeural"
    tts_rate: int = 0
    tts_volume: float = 1.0
    llm_provider: str = "ollama"
    llm_model: str = "llama3.2"
    openai_base_url: str = "https://api.openai.com/v1"
    grok_base_url: str = "https://api.x.ai/v1"
    anthropic_base_url: str = "https://api.anthropic.com"
    ollama_base_url: str = "http://localhost:11434"
    llm_temperature: float = 0.4
    llm_max_tokens: int = 512
    memory_turns: int = 12
    allow_shutdown: bool = False
    allow_shell: bool = False
    confirm_destructive: bool = True
    launch_at_startup: bool = False
    start_minimized: bool = True
    overlay_enabled: bool = True
    microphone_device: int | None = None
    sample_rate: int = 16000
    first_run: bool = True
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        extra = data.pop("extra", {}) or {}
        data.update(extra)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "NovaConfig":
        known = {f.name for f in fields(cls) if f.name != "extra"}
        kwargs: dict[str, Any] = {}
        extra: dict[str, Any] = {}
        merged = deepcopy(DEFAULTS)
        merged.update(data or {})
        for key, value in merged.items():
            if key in known:
                kwargs[key] = value
            elif key != "extra":
                extra[key] = value
        cfg = cls(**kwargs)
        cfg.extra = extra
        cfg.wake_phrase = (cfg.wake_phrase or "hey nova").strip().lower()
        cfg.voiceprint_threshold = float(min(0.99, max(0.3, cfg.voiceprint_threshold)))
        return cfg


class ConfigStore:
    """Load and save NovaConfig as JSON."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path else config_path()

    def load(self) -> NovaConfig:
        if not self.path.exists():
            cfg = NovaConfig.from_dict(DEFAULTS)
            self.save(cfg)
            return cfg
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raw = {}
        return NovaConfig.from_dict(raw)

    def save(self, config: NovaConfig) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = config.to_dict()
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
        tmp.replace(self.path)

    def update(self, **changes: Any) -> NovaConfig:
        cfg = self.load()
        data = cfg.to_dict()
        data.update(changes)
        updated = NovaConfig.from_dict(data)
        self.save(updated)
        return updated
