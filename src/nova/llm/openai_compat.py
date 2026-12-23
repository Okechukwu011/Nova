"""OpenAI-compatible chat provider used by OpenAI, Grok, and Ollama."""

from __future__ import annotations

import json
import logging
from typing import Any

import requests

from nova.llm.types import LLMResponse, ToolCall

logger = logging.getLogger("nova.llm")


class OpenAICompatibleProvider:
    def __init__(
        self,
        name: str,
        base_url: str,
        api_key: str | None = None,
        model: str = "gpt-4o-mini",
        timeout: float = 45.0,
        temperature: float = 0.4,
        max_tokens: int = 512,
    ) -> None:
        self.name = name
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key or ""
        self.model = model
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> LLMResponse:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        url = f"{self.base_url}/chat/completions"
        response = requests.post(url, headers=self._headers(), json=payload, timeout=self.timeout)
        response.raise_for_status()
        data = response.json()
        return self._parse(data)

    def _parse(self, data: dict[str, Any]) -> LLMResponse:
        choices = data.get("choices") or []
        if not choices:
            return LLMResponse(text="", raw=data, provider=self.name)
        message = choices[0].get("message") or {}
        text = message.get("content") or ""
        tool_calls: list[ToolCall] = []
        for item in message.get("tool_calls") or []:
            function = item.get("function") or {}
            raw_args = function.get("arguments") or "{}"
            if isinstance(raw_args, str):
                try:
                    args = json.loads(raw_args) if raw_args.strip() else {}
                except json.JSONDecodeError:
                    args = {"_raw": raw_args}
            else:
                args = dict(raw_args)
            tool_calls.append(
                ToolCall(
                    id=str(item.get("id") or function.get("name") or "tool"),
                    name=str(function.get("name") or ""),
                    arguments=args,
                )
            )
        # Ollama sometimes returns tool calls under a different shape.
        if not tool_calls and message.get("tool_calls") is None:
            for item in data.get("message", {}).get("tool_calls") or []:
                function = item.get("function") or item
                tool_calls.append(
                    ToolCall(
                        id=str(item.get("id") or function.get("name") or "tool"),
                        name=str(function.get("name") or ""),
                        arguments=function.get("arguments") or {},
                    )
                )
        return LLMResponse(text=text or "", tool_calls=tool_calls, raw=data, provider=self.name)

    def test_connection(self) -> tuple[bool, str]:
        try:
            url = f"{self.base_url}/models"
            response = requests.get(url, headers=self._headers(), timeout=8)
            if response.status_code >= 400:
                return False, f"HTTP {response.status_code}: {response.text[:200]}"
            return True, "Connected"
        except Exception as exc:
            return False, str(exc)

    def list_models(self) -> list[str]:
        try:
            response = requests.get(f"{self.base_url}/models", headers=self._headers(), timeout=8)
            response.raise_for_status()
            data = response.json()
            models = data.get("data") or data.get("models") or []
            names = []
            for item in models:
                if isinstance(item, str):
                    names.append(item)
                else:
                    names.append(str(item.get("id") or item.get("name") or ""))
            return [n for n in names if n]
        except Exception as exc:
            logger.info("Model listing failed for %s: %s", self.name, exc)
            return []
