"""Hybrid LLM router with tool-calling loop and memory."""

from __future__ import annotations

import json
import logging
from typing import Any, Callable, Protocol

from nova.config import NovaConfig
from nova.llm.anthropic import AnthropicProvider
from nova.llm.memory import ConversationMemory
from nova.llm.ollama import OllamaProvider
from nova.llm.openai_compat import OpenAICompatibleProvider
from nova.llm.types import LLMResponse, ToolCall
from nova.secrets import SecretStore

logger = logging.getLogger("nova.llm")


class SupportsChat(Protocol):
    name: str

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> LLMResponse:
        ...

    def test_connection(self) -> tuple[bool, str]:
        ...


ToolExecutor = Callable[[str, dict[str, Any]], str]


class EchoProvider:
    """Offline fallback so Nova still answers when no model is reachable."""

    name = "echo"

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> LLMResponse:
        user = ""
        for message in reversed(messages):
            if message.get("role") == "user":
                user = str(message.get("content") or "")
                break
        text = (
            "I heard you, but no AI backend is configured yet. "
            "Open Settings to add an API key or start Ollama."
        )
        if user:
            text = f"You said: {user}. {text}"
        return LLMResponse(text=text, provider=self.name)

    def test_connection(self) -> tuple[bool, str]:
        return True, "Offline fallback"

    def list_models(self) -> list[str]:
        return []


class LLMRouter:
    def __init__(
        self,
        provider: SupportsChat,
        memory: ConversationMemory | None = None,
        tools: list[dict[str, Any]] | None = None,
        executor: ToolExecutor | None = None,
        max_tool_rounds: int = 6,
    ) -> None:
        self.provider = provider
        self.memory = memory or ConversationMemory()
        self.tools = tools or []
        self.executor = executor
        self.max_tool_rounds = max_tool_rounds

    def set_provider(self, provider: SupportsChat) -> None:
        self.provider = provider

    def ask(self, user_text: str) -> str:
        self.memory.add("user", user_text)
        last_text = ""
        for _ in range(self.max_tool_rounds):
            response = self.provider.chat(self.memory.messages(), self.tools or None)
            if response.has_tool_calls:
                assistant_msg: dict[str, Any] = {
                    "role": "assistant",
                    "content": response.text or "",
                    "tool_calls": [
                        {
                            "id": call.id,
                            "type": "function",
                            "name": call.name,
                            "arguments": call.arguments,
                            "function": {"name": call.name, "arguments": json.dumps(call.arguments)},
                        }
                        for call in response.tool_calls
                    ],
                }
                self.memory._turns.append(assistant_msg)
                for call in response.tool_calls:
                    result = self._run_tool(call)
                    self.memory.add_tool_result(call.id, call.name, result)
                continue
            last_text = (response.text or "").strip()
            self.memory.add("assistant", last_text)
            return last_text
        last_text = last_text or "I reached the tool-call limit for this request."
        self.memory.add("assistant", last_text)
        return last_text

    def _run_tool(self, call: ToolCall) -> str:
        if self.executor is None:
            return f"Tool {call.name} is not available."
        try:
            return str(self.executor(call.name, call.arguments or {}))
        except Exception as exc:
            logger.exception("Tool %s failed", call.name)
            return f"Tool {call.name} failed: {exc}"


def build_provider(config: NovaConfig, secrets: SecretStore | None = None) -> SupportsChat:
    secrets = secrets or SecretStore()
    name = (config.llm_provider or "ollama").lower()
    temperature = config.llm_temperature
    max_tokens = config.llm_max_tokens
    if name == "openai":
        return OpenAICompatibleProvider(
            name="openai",
            base_url=config.openai_base_url,
            api_key=secrets.get("openai_api_key"),
            model=config.llm_model or "gpt-4o-mini",
            temperature=temperature,
            max_tokens=max_tokens,
        )
    if name in {"grok", "xai"}:
        return OpenAICompatibleProvider(
            name="grok",
            base_url=config.grok_base_url or "https://api.x.ai/v1",
            api_key=secrets.get("grok_api_key"),
            model=config.llm_model or "grok-2-latest",
            temperature=temperature,
            max_tokens=max_tokens,
        )
    if name in {"anthropic", "claude"}:
        return AnthropicProvider(
            api_key=secrets.get("anthropic_api_key"),
            model=config.llm_model or "claude-3-5-sonnet-latest",
            base_url=config.anthropic_base_url,
            temperature=temperature,
            max_tokens=max_tokens,
        )
    if name == "ollama":
        return OllamaProvider(
            base_url=config.ollama_base_url,
            model=config.llm_model or "llama3.2",
            temperature=temperature,
            max_tokens=max_tokens,
        )
    return EchoProvider()


def create_router(
    config: NovaConfig,
    secrets: SecretStore | None = None,
    tools: list[dict[str, Any]] | None = None,
    executor: ToolExecutor | None = None,
    provider: SupportsChat | None = None,
) -> LLMRouter:
    chosen = provider or build_provider(config, secrets)
    memory = ConversationMemory(max_turns=config.memory_turns)
    return LLMRouter(chosen, memory=memory, tools=tools, executor=executor)
