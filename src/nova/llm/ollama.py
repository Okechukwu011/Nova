"""Local Ollama provider with model discovery."""

from __future__ import annotations

import logging
from typing import Any

import requests

from nova.llm.openai_compat import OpenAICompatibleProvider
from nova.llm.types import LLMResponse

logger = logging.getLogger("nova.llm")


class OllamaProvider(OpenAICompatibleProvider):
    def __init__(
        self,
        base_url: str = "http://localhost:11434",
        model: str = "llama3.2",
        timeout: float = 60.0,
        temperature: float = 0.4,
        max_tokens: int = 512,
    ) -> None:
        root = base_url.rstrip("/")
        openai_base = root if root.endswith("/v1") else f"{root}/v1"
        super().__init__(
            name="ollama",
            base_url=openai_base,
            api_key="ollama",
            model=model,
            timeout=timeout,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        self.native_url = root[:-3] if root.endswith("/v1") else root

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> LLMResponse:
        try:
            return super().chat(messages, tools)
        except Exception as exc:
            logger.info("Ollama OpenAI-compatible chat failed (%s); trying native /api/chat", exc)
            return self._native_chat(messages, tools)

    def _native_chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": self.temperature},
        }
        if tools:
            payload["tools"] = tools
        response = requests.post(f"{self.native_url}/api/chat", json=payload, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()
        message = data.get("message") or {}
        fake = {
            "choices": [
                {
                    "message": {
                        "content": message.get("content") or "",
                        "tool_calls": message.get("tool_calls") or [],
                    }
                }
            ]
        }
        parsed = self._parse(fake)
        parsed.raw = data
        return parsed

    def test_connection(self) -> tuple[bool, str]:
        try:
            response = requests.get(f"{self.native_url}/api/tags", timeout=5)
            if response.status_code >= 400:
                return False, f"HTTP {response.status_code}"
            models = self.list_models()
            if models:
                return True, f"Connected ({len(models)} models)"
            return True, "Connected"
        except Exception as exc:
            return False, str(exc)

    def list_models(self) -> list[str]:
        try:
            response = requests.get(f"{self.native_url}/api/tags", timeout=5)
            response.raise_for_status()
            data = response.json()
            names = []
            for item in data.get("models") or []:
                names.append(str(item.get("name") or item.get("model") or ""))
            return [n for n in names if n]
        except Exception as exc:
            logger.info("Ollama discovery failed: %s", exc)
            return []
