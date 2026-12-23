"""Anthropic Claude Messages API provider with tool use."""

from __future__ import annotations

import json
import logging
from typing import Any

import requests

from nova.llm.types import LLMResponse, ToolCall

logger = logging.getLogger("nova.llm")


class AnthropicProvider:
    name = "anthropic"

    def __init__(
        self,
        api_key: str | None,
        model: str = "claude-3-5-sonnet-latest",
        base_url: str = "https://api.anthropic.com",
        timeout: float = 45.0,
        temperature: float = 0.4,
        max_tokens: int = 512,
    ) -> None:
        self.api_key = api_key or ""
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.temperature = temperature
        self.max_tokens = max_tokens

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "x-api-key": self.api_key,
            "anthropic-version": "2023-06-01",
        }

    def chat(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]] | None = None) -> LLMResponse:
        system = ""
        converted: list[dict[str, Any]] = []
        pending_tool_results: list[dict[str, Any]] = []
        for message in messages:
            role = message.get("role")
            if role == "system":
                system = str(message.get("content") or "")
                continue
            if role == "tool":
                pending_tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": message.get("tool_call_id"),
                        "content": str(message.get("content") or ""),
                    }
                )
                continue
            if pending_tool_results:
                converted.append({"role": "user", "content": pending_tool_results})
                pending_tool_results = []
            if role == "assistant" and message.get("tool_calls"):
                content = []
                if message.get("content"):
                    content.append({"type": "text", "text": message["content"]})
                for call in message["tool_calls"]:
                    content.append(
                        {
                            "type": "tool_use",
                            "id": call.get("id"),
                            "name": call.get("name") or (call.get("function") or {}).get("name"),
                            "input": call.get("arguments")
                            or json.loads((call.get("function") or {}).get("arguments") or "{}"),
                        }
                    )
                converted.append({"role": "assistant", "content": content})
            else:
                converted.append({"role": role, "content": str(message.get("content") or "")})
        if pending_tool_results:
            converted.append({"role": "user", "content": pending_tool_results})

        payload: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "messages": converted,
        }
        if system:
            payload["system"] = system
        if tools:
            payload["tools"] = [self._to_anthropic_tool(t) for t in tools]
        response = requests.post(
            f"{self.base_url}/v1/messages",
            headers=self._headers(),
            json=payload,
            timeout=self.timeout,
        )
        response.raise_for_status()
        return self._parse(response.json())

    def _to_anthropic_tool(self, tool: dict[str, Any]) -> dict[str, Any]:
        function = tool.get("function") or tool
        return {
            "name": function.get("name"),
            "description": function.get("description") or "",
            "input_schema": function.get("parameters") or {"type": "object", "properties": {}},
        }

    def _parse(self, data: dict[str, Any]) -> LLMResponse:
        text_parts: list[str] = []
        tool_calls: list[ToolCall] = []
        for block in data.get("content") or []:
            if block.get("type") == "text":
                text_parts.append(block.get("text") or "")
            elif block.get("type") == "tool_use":
                tool_calls.append(
                    ToolCall(
                        id=str(block.get("id") or block.get("name")),
                        name=str(block.get("name") or ""),
                        arguments=dict(block.get("input") or {}),
                    )
                )
        return LLMResponse(text="".join(text_parts).strip(), tool_calls=tool_calls, raw=data, provider=self.name)

    def test_connection(self) -> tuple[bool, str]:
        if not self.api_key:
            return False, "Missing Anthropic API key"
        try:
            response = requests.get(
                f"{self.base_url}/v1/models",
                headers=self._headers(),
                timeout=8,
            )
            if response.status_code >= 400:
                return False, f"HTTP {response.status_code}: {response.text[:200]}"
            return True, "Connected"
        except Exception as exc:
            return False, str(exc)

    def list_models(self) -> list[str]:
        ok, _ = self.test_connection()
        if not ok:
            return []
        try:
            response = requests.get(f"{self.base_url}/v1/models", headers=self._headers(), timeout=8)
            data = response.json()
            return [str(item.get("id")) for item in data.get("data") or [] if item.get("id")]
        except Exception:
            return []
