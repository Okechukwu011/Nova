"""Hybrid LLM router and tool-calling loop for OpenAI, Grok, Claude, and Ollama."""

from __future__ import annotations

from typing import Any

import pytest

from nova.config import NovaConfig
from nova.llm.anthropic import AnthropicProvider
from nova.llm.memory import ConversationMemory
from nova.llm.ollama import OllamaProvider
from nova.llm.openai_compat import OpenAICompatibleProvider
from nova.llm.router import LLMRouter, build_provider
from nova.llm.types import LLMResponse, ToolCall
from nova.secrets import SecretStore


class FakeResponse:
    def __init__(self, payload: dict[str, Any], status_code: int = 200) -> None:
        self._payload = payload
        self.status_code = status_code
        self.text = str(payload)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self) -> dict[str, Any]:
        return self._payload


class ScriptedProvider:
    def __init__(self, name: str, script: list[LLMResponse]) -> None:
        self.name = name
        self.script = list(script)
        self.calls: list[list[dict[str, Any]]] = []

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> LLMResponse:
        self.calls.append(messages)
        if not self.script:
            return LLMResponse(text="done", provider=self.name)
        return self.script.pop(0)

    def test_connection(self) -> tuple[bool, str]:
        return True, "ok"


def test_openai_compatible_parses_tool_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "choices": [
            {
                "message": {
                    "content": "",
                    "tool_calls": [
                        {
                            "id": "call_1",
                            "function": {"name": "open_application", "arguments": '{"name": "notepad"}'},
                        }
                    ],
                }
            }
        ]
    }

    def fake_post(url, headers=None, json=None, timeout=None):  # noqa: ANN001
        assert url.endswith("/chat/completions")
        assert json["model"] == "gpt-4o-mini"
        return FakeResponse(payload)

    monkeypatch.setattr("nova.llm.openai_compat.requests.post", fake_post)
    provider = OpenAICompatibleProvider("openai", "https://api.openai.com/v1", "sk-test", "gpt-4o-mini")
    response = provider.chat([{"role": "user", "content": "open notepad"}], tools=[{"type": "function"}])
    assert response.has_tool_calls
    assert response.tool_calls[0].name == "open_application"
    assert response.tool_calls[0].arguments["name"] == "notepad"


def test_grok_uses_xai_base_and_bearer(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = {}

    def fake_post(url, headers=None, json=None, timeout=None):  # noqa: ANN001
        seen["url"] = url
        seen["auth"] = headers.get("Authorization")
        return FakeResponse({"choices": [{"message": {"content": "Hello from Grok"}}]})

    monkeypatch.setattr("nova.llm.openai_compat.requests.post", fake_post)
    provider = OpenAICompatibleProvider("grok", "https://api.x.ai/v1", "xai-key", "grok-2-latest")
    response = provider.chat([{"role": "user", "content": "hi"}])
    assert seen["url"] == "https://api.x.ai/v1/chat/completions"
    assert seen["auth"] == "Bearer xai-key"
    assert response.text == "Hello from Grok"


def test_anthropic_tool_use_roundtrip(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "content": [
            {"type": "tool_use", "id": "toolu_1", "name": "web_search", "input": {"query": "weather"}},
        ]
    }

    def fake_post(url, headers=None, json=None, timeout=None):  # noqa: ANN001
        assert url.endswith("/v1/messages")
        assert headers["x-api-key"] == "anth-key"
        assert json["tools"][0]["name"] == "web_search"
        return FakeResponse(payload)

    monkeypatch.setattr("nova.llm.anthropic.requests.post", fake_post)
    provider = AnthropicProvider("anth-key", model="claude-3-5-sonnet-latest")
    tools = [
        {
            "type": "function",
            "function": {
                "name": "web_search",
                "description": "search",
                "parameters": {"type": "object", "properties": {"query": {"type": "string"}}},
            },
        }
    ]
    response = provider.chat([{"role": "system", "content": "sys"}, {"role": "user", "content": "search weather"}], tools)
    assert response.tool_calls[0].name == "web_search"
    assert response.tool_calls[0].arguments["query"] == "weather"


def test_ollama_discovery_and_native_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_get(url, headers=None, timeout=None):  # noqa: ANN001
        assert url.endswith("/api/tags")
        return FakeResponse({"models": [{"name": "llama3.2"}, {"name": "mistral"}]})

    def fake_post(url, headers=None, json=None, timeout=None):  # noqa: ANN001
        if url.endswith("/chat/completions"):
            raise RuntimeError("openai compat unavailable")
        assert url.endswith("/api/chat")
        return FakeResponse({"message": {"content": "Local reply", "tool_calls": []}})

    monkeypatch.setattr("nova.llm.ollama.requests.get", fake_get)
    monkeypatch.setattr("nova.llm.ollama.requests.post", fake_post)
    monkeypatch.setattr("nova.llm.openai_compat.requests.post", fake_post)
    provider = OllamaProvider("http://localhost:11434", model="llama3.2")
    ok, message = provider.test_connection()
    assert ok is True
    assert "2 models" in message
    assert provider.list_models() == ["llama3.2", "mistral"]
    response = provider.chat([{"role": "user", "content": "hi"}])
    assert response.text == "Local reply"


def test_tool_calling_loop_executes_and_returns_final_text() -> None:
    provider = ScriptedProvider(
        "openai",
        [
            LLMResponse(
                text="",
                tool_calls=[ToolCall(id="1", name="open_application", arguments={"name": "chrome"})],
                provider="openai",
            ),
            LLMResponse(text="Opened Chrome.", provider="openai"),
        ],
    )
    executed = []

    def executor(name: str, arguments: dict) -> str:
        executed.append((name, arguments))
        return "Opened chrome."

    router = LLMRouter(provider, memory=ConversationMemory(), tools=[{"type": "function"}], executor=executor)
    reply = router.ask("open chrome")
    assert reply == "Opened Chrome."
    assert executed == [("open_application", {"name": "chrome"})]
    follow = router.ask("thanks")
    assert follow == "done"
    roles = [m["role"] for m in router.memory.messages()]
    assert "user" in roles and "assistant" in roles


def test_memory_keeps_follow_up_context() -> None:
    memory = ConversationMemory(max_turns=4)
    memory.add("user", "open notepad")
    memory.add("assistant", "Opened notepad.")
    memory.add("user", "close it")
    messages = memory.messages()
    assert messages[0]["role"] == "system"
    assert messages[-1]["content"] == "close it"


def test_build_provider_selects_each_backend(isolated_data_dir, monkeypatch: pytest.MonkeyPatch) -> None:
    secrets = SecretStore(fallback_path=isolated_data_dir / "secrets.json")
    secrets.set("openai_api_key", "sk")
    secrets.set("grok_api_key", "gk")
    secrets.set("anthropic_api_key", "ak")
    openai = build_provider(NovaConfig.from_dict({"llm_provider": "openai", "llm_model": "gpt-4o"}), secrets)
    grok = build_provider(NovaConfig.from_dict({"llm_provider": "grok", "llm_model": "grok-2"}), secrets)
    claude = build_provider(NovaConfig.from_dict({"llm_provider": "anthropic", "llm_model": "claude"}), secrets)
    ollama = build_provider(NovaConfig.from_dict({"llm_provider": "ollama"}), secrets)
    assert openai.name == "openai"
    assert grok.name == "grok"
    assert grok.base_url == "https://api.x.ai/v1"
    assert claude.name == "anthropic"
    assert ollama.name == "ollama"
