"""Tool schemas and dispatch for the hybrid LLM loop."""

from __future__ import annotations

from typing import Any, Callable

from nova.platform.system import SystemController, get_system_controller
from nova.tools.productivity import ProductivityHub
from nova.tools.safety import SafetyPolicy


def _fn(name: str, description: str, properties: dict[str, Any] | None = None, required: list[str] | None = None) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": properties or {},
                "required": required or [],
            },
        },
    }


TOOL_SPECS: list[dict[str, Any]] = [
    _fn("open_application", "Open a Windows application by name.", {"name": {"type": "string"}}, ["name"]),
    _fn("close_application", "Close a Windows application by name.", {"name": {"type": "string"}}, ["name"]),
    _fn("open_url", "Open a URL in the default browser.", {"url": {"type": "string"}}, ["url"]),
    _fn("web_search", "Search the web in the default browser.", {"query": {"type": "string"}}, ["query"]),
    _fn("volume_up", "Increase system volume.", {"step": {"type": "integer"}}),
    _fn("volume_down", "Decrease system volume.", {"step": {"type": "integer"}}),
    _fn("volume_mute", "Mute or unmute system audio.", {"muted": {"type": "boolean"}}),
    _fn("media_play_pause", "Play or pause media."),
    _fn("media_next", "Skip to the next media track."),
    _fn("media_previous", "Go to the previous media track."),
    _fn("lock_screen", "Lock the Windows screen."),
    _fn("sleep_pc", "Put the PC to sleep. Requires confirmation."),
    _fn("shutdown_pc", "Shut down the PC. Requires Settings opt-in and confirmation."),
    _fn("restart_pc", "Restart the PC. Requires Settings opt-in and confirmation."),
    _fn("take_screenshot", "Take a screenshot and return the saved path."),
    _fn("read_clipboard", "Read text from the clipboard."),
    _fn("write_clipboard", "Write text to the clipboard.", {"text": {"type": "string"}}, ["text"]),
    _fn("type_text", "Type or dictate text into the active window.", {"text": {"type": "string"}}, ["text"]),
    _fn("set_timer", "Start a countdown timer.", {"seconds": {"type": "number"}, "label": {"type": "string"}}, ["seconds"]),
    _fn("set_reminder", "Set a reminder.", {"seconds": {"type": "number"}, "message": {"type": "string"}}, ["seconds", "message"]),
    _fn("write_note", "Save a quick local note.", {"text": {"type": "string"}, "title": {"type": "string"}}, ["text"]),
    _fn("list_notes", "List recently saved notes."),
    _fn("search_files", "Search local files by name.", {"query": {"type": "string"}}, ["query"]),
    _fn("get_datetime", "Get the current local date and time."),
    _fn("pc_status", "Report battery, CPU, and RAM status."),
    _fn(
        "run_shell_command",
        "Run a shell command. Disabled unless opted in, and always confirmed.",
        {"command": {"type": "string"}},
        ["command"],
    ),
]


class ToolRegistry:
    def __init__(
        self,
        controller: SystemController | None = None,
        policy: SafetyPolicy | None = None,
        productivity: ProductivityHub | None = None,
    ) -> None:
        self.controller = controller or get_system_controller()
        self.policy = policy or SafetyPolicy()
        self.productivity = productivity or ProductivityHub(self.controller)
        self.handlers: dict[str, Callable[[dict[str, Any]], str]] = {
            "open_application": lambda a: self.controller.open_application(str(a.get("name", ""))),
            "close_application": lambda a: self._guard("close_application", f"Close {a.get('name')}?", lambda: self.controller.close_application(str(a.get("name", "")))),
            "open_url": lambda a: self.controller.open_url(str(a.get("url", ""))),
            "web_search": lambda a: self.controller.web_search(str(a.get("query", ""))),
            "volume_up": lambda a: self.controller.volume_up(int(a.get("step") or 10)),
            "volume_down": lambda a: self.controller.volume_down(int(a.get("step") or 10)),
            "volume_mute": lambda a: self.controller.volume_mute(a.get("muted") if "muted" in a else None),
            "media_play_pause": lambda a: self.controller.media_play_pause(),
            "media_next": lambda a: self.controller.media_next(),
            "media_previous": lambda a: self.controller.media_previous(),
            "lock_screen": lambda a: self.controller.lock_screen(),
            "sleep_pc": lambda a: self._guard("sleep_pc", "Put this PC to sleep?", self.controller.sleep),
            "shutdown_pc": lambda a: self._guard("shutdown_pc", "Shut down this PC?", lambda: self.controller.shutdown(False)),
            "restart_pc": lambda a: self._guard("restart_pc", "Restart this PC?", lambda: self.controller.shutdown(True)),
            "take_screenshot": lambda a: f"Saved screenshot to {self.controller.screenshot()}",
            "read_clipboard": lambda a: self.controller.read_clipboard() or "(clipboard is empty)",
            "write_clipboard": lambda a: self.controller.write_clipboard(str(a.get("text", ""))),
            "type_text": lambda a: self.controller.type_text(str(a.get("text", ""))),
            "set_timer": lambda a: self.productivity.set_timer(float(a.get("seconds") or 1), str(a.get("label") or "Timer")),
            "set_reminder": lambda a: self.productivity.set_reminder(float(a.get("seconds") or 1), str(a.get("message") or "Reminder")),
            "write_note": lambda a: f"Saved note to {self.controller.write_note(str(a.get('text', '')), a.get('title'))}",
            "list_notes": lambda a: "\n".join(self.controller.list_notes()) or "No notes yet.",
            "search_files": lambda a: self._format_files(str(a.get("query", ""))),
            "get_datetime": lambda a: self.controller.now(),
            "pc_status": lambda a: self._format_status(),
            "run_shell_command": lambda a: self._guard(
                "run_shell_command",
                f"Run this command?\n{a.get('command')}",
                lambda: self.controller.run_shell(str(a.get("command", ""))),
            ),
        }

    def specs(self) -> list[dict[str, Any]]:
        return list(TOOL_SPECS)

    def execute(self, name: str, arguments: dict[str, Any] | None = None) -> str:
        handler = self.handlers.get(name)
        if handler is None:
            return f"Unknown tool: {name}"
        return handler(arguments or {})

    def _guard(self, tool_name: str, summary: str, action: Callable[[], str]) -> str:
        allowed, reason = self.policy.check(tool_name, summary)
        if not allowed:
            return reason
        return action()

    def _format_files(self, query: str) -> str:
        hits = self.controller.search_files(query)
        if not hits:
            return "No matching files found."
        return "\n".join(hits[:10])

    def _format_status(self) -> str:
        info = self.controller.pc_status()
        battery = info.get("battery")
        if battery:
            batt = f"battery {battery['percent']}%{' charging' if battery.get('plugged_in') else ''}"
        else:
            batt = "no battery reported"
        return (
            f"CPU {info['cpu_percent']}%, RAM {info['ram_percent']}% "
            f"({info['ram_used_gb']} / {info['ram_total_gb']} GB), {batt}."
        )


def build_tool_registry(
    controller: SystemController | None = None,
    policy: SafetyPolicy | None = None,
) -> ToolRegistry:
    return ToolRegistry(controller=controller, policy=policy)
