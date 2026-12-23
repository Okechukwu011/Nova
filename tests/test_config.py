"""Config and secret persistence."""

from __future__ import annotations

from pathlib import Path

from nova.config import ConfigStore, NovaConfig
from nova.secrets import SecretStore


def test_config_roundtrip(isolated_data_dir: Path) -> None:
    store = ConfigStore(isolated_data_dir / "config.json")
    cfg = store.load()
    assert cfg.wake_phrase == "hey nova"
    cfg.wake_phrase = "hey computer"
    cfg.owner_lock_enabled = False
    cfg.voiceprint_threshold = 0.81
    cfg.llm_provider = "grok"
    store.save(cfg)
    loaded = store.load()
    assert loaded.wake_phrase == "hey computer"
    assert loaded.owner_lock_enabled is False
    assert loaded.voiceprint_threshold == 0.81
    assert loaded.llm_provider == "grok"


def test_config_update_and_threshold_clamp(isolated_data_dir: Path) -> None:
    store = ConfigStore(isolated_data_dir / "config.json")
    updated = store.update(voiceprint_threshold=1.5, wake_phrase="  Hey Nova  ")
    assert updated.voiceprint_threshold == 0.99
    assert updated.wake_phrase == "hey nova"


def test_defaults_when_file_missing(isolated_data_dir: Path) -> None:
    store = ConfigStore(isolated_data_dir / "missing.json")
    cfg = store.load()
    assert isinstance(cfg, NovaConfig)
    assert store.path.exists()


def test_secret_store_fallback(isolated_data_dir: Path, monkeypatch) -> None:
    path = isolated_data_dir / "secrets.json"
    store = SecretStore(fallback_path=path)
    store._keyring = None
    store.set("openai_api_key", "sk-test-123")
    store.set("grok_api_key", "xai-abc")
    assert store.get("openai_api_key") == "sk-test-123"
    assert store.has("grok_api_key")
    store.delete("openai_api_key")
    assert store.get("openai_api_key") is None
    monkeypatch.setenv("NOVA_ANTHROPIC_API_KEY", "from-env")
    assert store.get("anthropic_api_key") == "from-env"
