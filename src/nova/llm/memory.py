"""Short-term conversational memory."""

from __future__ import annotations

from collections import deque
from typing import Any


SYSTEM_PROMPT = (
    "You are Nova, a Windows desktop voice assistant. "
    "The owner wakes you by saying Hey Nova. "
    "Keep spoken replies concise and natural, without markdown. "
    "Use tools for PC control, search, timers, notes, and status. "
    "Never invent tool results. If a destructive action needs confirmation, say so."
)


class ConversationMemory:
    def __init__(self, max_turns: int = 12, system_prompt: str = SYSTEM_PROMPT) -> None:
        self.max_turns = max(2, max_turns)
        self.system_prompt = system_prompt
        self._turns: deque[dict[str, Any]] = deque()

    def reset(self) -> None:
        self._turns.clear()

    def add(self, role: str, content: Any, **extra: Any) -> None:
        message = {"role": role, "content": content}
        message.update(extra)
        self._turns.append(message)
        self._trim()

    def add_tool_result(self, tool_call_id: str, name: str, content: str) -> None:
        self._turns.append(
            {
                "role": "tool",
                "tool_call_id": tool_call_id,
                "name": name,
                "content": content,
            }
        )
        self._trim()

    def messages(self) -> list[dict[str, Any]]:
        return [{"role": "system", "content": self.system_prompt}, *list(self._turns)]

    def _trim(self) -> None:
        # Keep roughly max_turns user/assistant pairs, plus tool messages.
        while self._user_assistant_count() > self.max_turns * 2 and self._turns:
            self._turns.popleft()

    def _user_assistant_count(self) -> int:
        return sum(1 for m in self._turns if m.get("role") in {"user", "assistant"})
