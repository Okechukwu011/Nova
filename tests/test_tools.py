"""Windows system control tools and safety confirmations."""

from __future__ import annotations

from nova.platform.startup import is_startup_enabled, set_startup_enabled
from nova.platform.system import MockSystemController, resolve_app_key
from nova.tools.registry import ToolRegistry
from nova.tools.safety import SafetyPolicy


def test_open_close_and_web_tools() -> None:
    controller = MockSystemController()
    registry = ToolRegistry(controller=controller, policy=SafetyPolicy(confirm=lambda _: True, confirm_destructive=False))
    opened = registry.execute("open_application", {"name": "Google Chrome"})
    assert "chrome" in opened.lower()
    registry.execute("open_application", {"name": "notepad"})
    registry.execute("close_application", {"name": "notepad"})
    registry.execute("web_search", {"query": "nova assistant"})
    registry.execute("open_url", {"url": "https://example.com"})
    assert "notepad" in controller.opened_apps
    assert "notepad" in controller.closed_apps
    assert any("google.com/search" in url for url in controller.opened_urls)
    assert "https://example.com" in controller.opened_urls


def test_system_controls_and_clipboard() -> None:
    controller = MockSystemController()
    registry = ToolRegistry(controller=controller, policy=SafetyPolicy(confirm_destructive=False))
    registry.execute("volume_up", {"step": 10})
    registry.execute("volume_down", {"step": 5})
    registry.execute("volume_mute", {})
    registry.execute("media_play_pause", {})
    registry.execute("media_next", {})
    registry.execute("media_previous", {})
    registry.execute("lock_screen", {})
    registry.execute("write_clipboard", {"text": "hello nova"})
    assert registry.execute("read_clipboard", {}) == "hello nova"
    registry.execute("type_text", {"text": "dictated"})
    path = registry.execute("take_screenshot", {})
    assert "screenshot" in path.lower()
    assert controller.locked is True
    assert controller.typed == ["dictated"]
    status = registry.execute("pc_status", {})
    assert "CPU" in status and "RAM" in status
    assert registry.execute("get_datetime", {})


def test_notes_files_and_timers(isolated_data_dir) -> None:
    controller = MockSystemController()
    registry = ToolRegistry(controller=controller, policy=SafetyPolicy(confirm_destructive=False))
    saved = registry.execute("write_note", {"text": "buy milk", "title": "todo"})
    assert "Saved note" in saved
    notes = registry.execute("list_notes", {})
    assert "todo" in notes
    timer_msg = registry.execute("set_timer", {"seconds": 1, "label": "tea"})
    assert "tea" in timer_msg
    reminder = registry.execute("set_reminder", {"seconds": 1, "message": "stand up"})
    assert "stand up" in reminder


def test_shutdown_blocked_without_opt_in() -> None:
    controller = MockSystemController()
    registry = ToolRegistry(
        controller=controller,
        policy=SafetyPolicy(allow_shutdown=False, confirm=lambda _: True),
    )
    result = registry.execute("shutdown_pc", {})
    assert "disabled" in result.lower()
    assert "shutdown" not in controller.log.names()


def test_shutdown_requires_confirmation() -> None:
    controller = MockSystemController()
    denied = ToolRegistry(
        controller=controller,
        policy=SafetyPolicy(allow_shutdown=True, confirm_destructive=True, confirm=lambda _: False),
    )
    assert "cancelled" in denied.execute("restart_pc", {}).lower()
    allowed = ToolRegistry(
        controller=controller,
        policy=SafetyPolicy(allow_shutdown=True, confirm_destructive=True, confirm=lambda _: True),
    )
    assert "Restarting" in allowed.execute("restart_pc", {})
    assert "restart" in controller.log.names()


def test_shell_requires_opt_in_and_confirmation() -> None:
    controller = MockSystemController()
    blocked = ToolRegistry(controller=controller, policy=SafetyPolicy(allow_shell=False, confirm=lambda _: True))
    assert "disabled" in blocked.execute("run_shell_command", {"command": "echo hi"}).lower()
    allowed = ToolRegistry(
        controller=controller,
        policy=SafetyPolicy(allow_shell=True, confirm_destructive=True, confirm=lambda _: True),
    )
    result = allowed.execute("run_shell_command", {"command": "echo hi"})
    assert "echo hi" in result


def test_explorer_close_blocked() -> None:
    controller = MockSystemController()
    registry = ToolRegistry(
        controller=controller,
        policy=SafetyPolicy(confirm=lambda _: True, confirm_destructive=True),
    )
    result = registry.execute("close_application", {"name": "file explorer"})
    assert "blocked" in result.lower()


def test_app_alias_resolution() -> None:
    assert resolve_app_key("VS Code") == "vscode"
    assert resolve_app_key("calculator") == "calculator"
    assert resolve_app_key("Microsoft Edge") == "edge"


def test_startup_registry_mock() -> None:
    assert is_startup_enabled() is False
    assert set_startup_enabled(True) is True
    assert is_startup_enabled() is True
    set_startup_enabled(False)
    assert is_startup_enabled() is False
