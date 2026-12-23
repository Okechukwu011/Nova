"""Safety guardrails for destructive or sensitive actions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

ConfirmFn = Callable[[str], bool]


DESTRUCTIVE_TOOLS = {
    "shutdown_pc",
    "restart_pc",
    "run_shell_command",
    "sleep_pc",
}

SENSITIVE_TOOLS = {
    "write_clipboard",
    "type_text",
    "close_application",
}


@dataclass
class SafetyPolicy:
    allow_shutdown: bool = False
    allow_shell: bool = False
    confirm_destructive: bool = True
    confirm: ConfirmFn | None = None

    def check(self, tool_name: str, summary: str) -> tuple[bool, str]:
        if tool_name in {"shutdown_pc", "restart_pc"} and not self.allow_shutdown:
            return False, "Shutdown and restart are disabled in Settings."
        if tool_name == "run_shell_command" and not self.allow_shell:
            return False, "Arbitrary shell commands are disabled in Settings."
        needs_confirm = self.confirm_destructive and tool_name in DESTRUCTIVE_TOOLS | {"close_application"}
        if needs_confirm:
            if self.confirm is None:
                return False, f"Confirmation required: {summary}"
            if not self.confirm(summary):
                return False, "The owner cancelled that action."
        return True, ""
