"""Windows system control surface with a recording mock for non-Windows hosts."""

from __future__ import annotations

import datetime as dt
import logging
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
from urllib.parse import quote_plus

import psutil

from nova.paths import notes_dir, screenshots_dir
from nova.platform.detect import is_windows

logger = logging.getLogger("nova.platform")

APP_ALIASES: dict[str, list[str]] = {
    "chrome": ["chrome", "google chrome", "google-chrome"],
    "edge": ["msedge", "microsoft edge", "edge"],
    "firefox": ["firefox"],
    "vscode": ["code", "vs code", "visual studio code", "vscode"],
    "notepad": ["notepad"],
    "calculator": ["calc", "calculator"],
    "explorer": ["explorer", "file explorer", "files"],
    "spotify": ["spotify"],
    "terminal": ["wt", "windows terminal", "cmd", "terminal"],
    "powershell": ["powershell", "pwsh"],
    "settings": ["ms-settings:", "settings"],
    "paint": ["mspaint", "paint"],
    "word": ["winword", "word"],
    "excel": ["excel"],
    "outlook": ["outlook"],
    "teams": ["ms-teams", "teams"],
    "discord": ["discord"],
    "slack": ["slack"],
    "steam": ["steam"],
    "taskmgr": ["taskmgr", "task manager"],
    "snipping": ["snippingtool", "snipping tool"],
}

WINDOWS_LAUNCH: dict[str, list[str]] = {
    "chrome": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        "chrome",
    ],
    "edge": [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        "msedge",
    ],
    "firefox": [
        r"C:\Program Files\Mozilla Firefox\firefox.exe",
        "firefox",
    ],
    "vscode": [
        "code",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe"),
    ],
    "notepad": ["notepad.exe"],
    "calculator": ["calc.exe"],
    "explorer": ["explorer.exe"],
    "spotify": [
        os.path.expandvars(r"%APPDATA%\Spotify\Spotify.exe"),
        "spotify",
    ],
    "terminal": ["wt.exe", "cmd.exe"],
    "powershell": ["powershell.exe"],
    "settings": ["ms-settings:"],
    "paint": ["mspaint.exe"],
    "word": ["winword.exe"],
    "excel": ["excel.exe"],
    "outlook": ["outlook.exe"],
    "teams": ["ms-teams.exe"],
    "discord": [os.path.expandvars(r"%LOCALAPPDATA%\Discord\Update.exe")],
    "slack": [os.path.expandvars(r"%LOCALAPPDATA%\slack\slack.exe")],
    "steam": [r"C:\Program Files (x86)\Steam\steam.exe"],
    "taskmgr": ["taskmgr.exe"],
    "snipping": ["snippingtool.exe"],
}

PROCESS_NAMES: dict[str, list[str]] = {
    "chrome": ["chrome.exe"],
    "edge": ["msedge.exe"],
    "firefox": ["firefox.exe"],
    "vscode": ["Code.exe", "code.exe"],
    "notepad": ["notepad.exe"],
    "calculator": ["CalculatorApp.exe", "Calculator.exe", "calc.exe"],
    "explorer": ["explorer.exe"],
    "spotify": ["Spotify.exe"],
    "terminal": ["WindowsTerminal.exe", "cmd.exe"],
    "powershell": ["powershell.exe", "pwsh.exe"],
    "paint": ["mspaint.exe"],
    "word": ["WINWORD.EXE"],
    "excel": ["EXCEL.EXE"],
    "outlook": ["OUTLOOK.EXE"],
    "teams": ["ms-teams.exe", "Teams.exe"],
    "discord": ["Discord.exe"],
    "slack": ["slack.exe"],
    "steam": ["steam.exe"],
    "taskmgr": ["Taskmgr.exe"],
}


def resolve_app_key(name: str) -> str | None:
    needle = (name or "").strip().lower()
    if not needle:
        return None
    if needle in APP_ALIASES:
        return needle
    for key, aliases in APP_ALIASES.items():
        if needle == key or needle in aliases or any(needle in a or a in needle for a in aliases):
            return key
    return None


@dataclass
class ActionLog:
    actions: list[dict[str, Any]] = field(default_factory=list)

    def record(self, action: str, **payload: Any) -> None:
        self.actions.append({"action": action, **payload})

    def clear(self) -> None:
        self.actions.clear()

    def names(self) -> list[str]:
        return [item["action"] for item in self.actions]


class SystemController:
    """Abstract OS integration used by tools and tests."""

    def __init__(self) -> None:
        self.log = ActionLog()
        self.clipboard = ""
        self.volume = 50
        self.muted = False
        self.media_state = "stopped"
        self.locked = False
        self.asleep = False
        self.typed: list[str] = []
        self.opened_urls: list[str] = []
        self.opened_apps: list[str] = []
        self.closed_apps: list[str] = []
        self.notifications: list[tuple[str, str]] = []
        self.confirm_handler: Callable[[str], bool] | None = None

    def open_application(self, name: str) -> str:
        raise NotImplementedError

    def close_application(self, name: str) -> str:
        raise NotImplementedError

    def open_url(self, url: str) -> str:
        raise NotImplementedError

    def web_search(self, query: str) -> str:
        url = f"https://www.google.com/search?q={quote_plus(query)}"
        return self.open_url(url)

    def volume_up(self, step: int = 10) -> str:
        raise NotImplementedError

    def volume_down(self, step: int = 10) -> str:
        raise NotImplementedError

    def volume_mute(self, muted: bool | None = None) -> str:
        raise NotImplementedError

    def media_play_pause(self) -> str:
        raise NotImplementedError

    def media_next(self) -> str:
        raise NotImplementedError

    def media_previous(self) -> str:
        raise NotImplementedError

    def lock_screen(self) -> str:
        raise NotImplementedError

    def sleep(self) -> str:
        raise NotImplementedError

    def shutdown(self, restart: bool = False) -> str:
        raise NotImplementedError

    def screenshot(self) -> str:
        raise NotImplementedError

    def read_clipboard(self) -> str:
        raise NotImplementedError

    def write_clipboard(self, text: str) -> str:
        raise NotImplementedError

    def type_text(self, text: str) -> str:
        raise NotImplementedError

    def notify(self, title: str, message: str) -> str:
        raise NotImplementedError

    def pc_status(self) -> dict[str, Any]:
        battery = psutil.sensors_battery()
        vm = psutil.virtual_memory()
        info: dict[str, Any] = {
            "cpu_percent": psutil.cpu_percent(interval=0.05),
            "ram_percent": vm.percent,
            "ram_used_gb": round(vm.used / (1024**3), 2),
            "ram_total_gb": round(vm.total / (1024**3), 2),
            "boot_time": dt.datetime.fromtimestamp(psutil.boot_time()).isoformat(timespec="seconds"),
        }
        if battery is None:
            info["battery"] = None
        else:
            info["battery"] = {
                "percent": battery.percent,
                "plugged_in": bool(battery.power_plugged),
                "secs_left": battery.secsleft,
            }
        return info

    def now(self) -> str:
        return dt.datetime.now().strftime("%A, %B %d, %Y %I:%M %p")

    def search_files(self, query: str, roots: list[Path] | None = None, limit: int = 20) -> list[str]:
        needle = (query or "").strip().lower()
        if not needle:
            return []
        search_roots = roots or [Path.home()]
        hits: list[str] = []
        deadline = time.time() + 2.5
        for root in search_roots:
            if not root.exists():
                continue
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if not d.startswith(".")][:50]
                for filename in filenames:
                    if needle in filename.lower():
                        hits.append(str(Path(dirpath) / filename))
                        if len(hits) >= limit:
                            return hits
                if time.time() > deadline:
                    return hits
        return hits

    def write_note(self, text: str, title: str | None = None) -> str:
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        safe_title = "".join(ch if ch.isalnum() or ch in "-_ " else "_" for ch in (title or "note")).strip()
        path = notes_dir() / f"{stamp}-{safe_title or 'note'}.txt"
        path.write_text(text, encoding="utf-8")
        self.log.record("write_note", path=str(path))
        return str(path)

    def list_notes(self, limit: int = 10) -> list[str]:
        files = sorted(notes_dir().glob("*.txt"), reverse=True)
        return [str(p) for p in files[:limit]]

    def run_shell(self, command: str) -> str:
        raise NotImplementedError


class MockSystemController(SystemController):
    """Records actions instead of touching a real desktop. Used on Linux tests."""

    def open_application(self, name: str) -> str:
        key = resolve_app_key(name) or name
        self.opened_apps.append(key)
        self.log.record("open_application", name=key)
        return f"Opened {key}."

    def close_application(self, name: str) -> str:
        key = resolve_app_key(name) or name
        if key == "explorer":
            return "Closing File Explorer is blocked for safety."
        self.closed_apps.append(key)
        self.log.record("close_application", name=key)
        return f"Closed {key}."

    def open_url(self, url: str) -> str:
        if not url.startswith(("http://", "https://", "ms-settings:")):
            url = "https://" + url
        self.opened_urls.append(url)
        self.log.record("open_url", url=url)
        return f"Opened {url}."

    def volume_up(self, step: int = 10) -> str:
        self.volume = min(100, self.volume + int(step))
        self.muted = False
        self.log.record("volume_up", volume=self.volume)
        return f"Volume {self.volume}%."

    def volume_down(self, step: int = 10) -> str:
        self.volume = max(0, self.volume - int(step))
        self.log.record("volume_down", volume=self.volume)
        return f"Volume {self.volume}%."

    def volume_mute(self, muted: bool | None = None) -> str:
        self.muted = (not self.muted) if muted is None else bool(muted)
        self.log.record("volume_mute", muted=self.muted)
        return "Muted." if self.muted else "Unmuted."

    def media_play_pause(self) -> str:
        self.media_state = "paused" if self.media_state == "playing" else "playing"
        self.log.record("media_play_pause", state=self.media_state)
        return f"Media {self.media_state}."

    def media_next(self) -> str:
        self.log.record("media_next")
        return "Skipped to the next track."

    def media_previous(self) -> str:
        self.log.record("media_previous")
        return "Went back to the previous track."

    def lock_screen(self) -> str:
        self.locked = True
        self.log.record("lock_screen")
        return "Locked the screen."

    def sleep(self) -> str:
        self.asleep = True
        self.log.record("sleep")
        return "Putting the PC to sleep."

    def shutdown(self, restart: bool = False) -> str:
        action = "restart" if restart else "shutdown"
        self.log.record(action)
        return "Restarting the PC." if restart else "Shutting down the PC."

    def screenshot(self) -> str:
        path = screenshots_dir() / f"mock-{int(time.time())}.png"
        path.write_bytes(b"\x89PNG\r\n\x1a\n")
        self.log.record("screenshot", path=str(path))
        return str(path)

    def read_clipboard(self) -> str:
        self.log.record("read_clipboard")
        return self.clipboard

    def write_clipboard(self, text: str) -> str:
        self.clipboard = text
        self.log.record("write_clipboard", text=text)
        return "Copied to the clipboard."

    def type_text(self, text: str) -> str:
        self.typed.append(text)
        self.log.record("type_text", text=text)
        return f"Typed {len(text)} characters."

    def notify(self, title: str, message: str) -> str:
        self.notifications.append((title, message))
        self.log.record("notify", title=title, message=message)
        return "Notification sent."

    def run_shell(self, command: str) -> str:
        self.log.record("run_shell", command=command)
        return f"Mock shell executed: {command}"


class WindowsSystemController(MockSystemController):
    """Real Windows integration. Falls back to mock behaviour if an API is missing."""

    def open_application(self, name: str) -> str:
        key = resolve_app_key(name)
        candidates = WINDOWS_LAUNCH.get(key or "", [])
        launched = False
        target = name
        if key == "settings" or (candidates and candidates[0].startswith("ms-settings:")):
            os.startfile("ms-settings:")  # type: ignore[attr-defined]
            launched = True
            target = "settings"
        else:
            search = candidates + [name, f"{name}.exe"]
            for candidate in search:
                if not candidate:
                    continue
                path = Path(candidate)
                try:
                    if path.exists():
                        os.startfile(str(path))  # type: ignore[attr-defined]
                        launched = True
                        target = key or name
                        break
                    if shutil.which(candidate):
                        subprocess.Popen([candidate], shell=False)
                        launched = True
                        target = key or name
                        break
                except OSError as exc:
                    logger.debug("Launch candidate %s failed: %s", candidate, exc)
            if not launched:
                try:
                    subprocess.Popen(["cmd", "/c", "start", "", name], shell=False)
                    launched = True
                    target = name
                except OSError as exc:
                    return f"Could not open {name}: {exc}"
        self.opened_apps.append(target)
        self.log.record("open_application", name=target)
        return f"Opened {target}."

    def close_application(self, name: str) -> str:
        key = resolve_app_key(name) or name.lower()
        if key == "explorer":
            return "Closing File Explorer is blocked for safety."
        processes = PROCESS_NAMES.get(key, [f"{name}.exe" if not name.lower().endswith(".exe") else name])
        closed_any = False
        for proc_name in processes:
            try:
                result = subprocess.run(
                    ["taskkill", "/IM", proc_name, "/F"],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if result.returncode == 0:
                    closed_any = True
            except OSError:
                continue
        self.closed_apps.append(key)
        self.log.record("close_application", name=key, closed=closed_any)
        if closed_any:
            return f"Closed {key}."
        return f"I couldn't find {key} running."

    def open_url(self, url: str) -> str:
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        webbrowser.open(url)
        self.opened_urls.append(url)
        self.log.record("open_url", url=url)
        return f"Opened {url}."

    def _endpoint_volume(self):
        from ctypes import POINTER, cast

        from comtypes import CLSCTX_ALL
        from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

        devices = AudioUtilities.GetSpeakers()
        interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
        return cast(interface, POINTER(IAudioEndpointVolume))

    def volume_up(self, step: int = 10) -> str:
        try:
            volume = self._endpoint_volume()
            current = volume.GetMasterVolumeLevelScalar()
            nxt = min(1.0, current + (step / 100.0))
            volume.SetMasterVolumeLevelScalar(nxt, None)
            self.volume = int(round(nxt * 100))
            self.log.record("volume_up", volume=self.volume)
            return f"Volume {self.volume}%."
        except Exception as exc:
            logger.warning("pycaw volume_up failed: %s", exc)
            return super().volume_up(step)

    def volume_down(self, step: int = 10) -> str:
        try:
            volume = self._endpoint_volume()
            current = volume.GetMasterVolumeLevelScalar()
            nxt = max(0.0, current - (step / 100.0))
            volume.SetMasterVolumeLevelScalar(nxt, None)
            self.volume = int(round(nxt * 100))
            self.log.record("volume_down", volume=self.volume)
            return f"Volume {self.volume}%."
        except Exception as exc:
            logger.warning("pycaw volume_down failed: %s", exc)
            return super().volume_down(step)

    def volume_mute(self, muted: bool | None = None) -> str:
        try:
            volume = self._endpoint_volume()
            current = bool(volume.GetMute())
            target = (not current) if muted is None else bool(muted)
            volume.SetMute(target, None)
            self.muted = target
            self.log.record("volume_mute", muted=self.muted)
            return "Muted." if self.muted else "Unmuted."
        except Exception as exc:
            logger.warning("pycaw mute failed: %s", exc)
            return super().volume_mute(muted)

    def _send_vk(self, vk: int) -> None:
        import ctypes

        KEYEVENTF_KEYUP = 0x0002
        ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)

    def media_play_pause(self) -> str:
        try:
            self._send_vk(0xB3)  # VK_MEDIA_PLAY_PAUSE
        except Exception:
            pass
        return super().media_play_pause()

    def media_next(self) -> str:
        try:
            self._send_vk(0xB0)
        except Exception:
            pass
        return super().media_next()

    def media_previous(self) -> str:
        try:
            self._send_vk(0xB1)
        except Exception:
            pass
        return super().media_previous()

    def lock_screen(self) -> str:
        try:
            import ctypes

            ctypes.windll.user32.LockWorkStation()
        except Exception as exc:
            return f"Could not lock the screen: {exc}"
        self.locked = True
        self.log.record("lock_screen")
        return "Locked the screen."

    def sleep(self) -> str:
        try:
            import ctypes

            ctypes.windll.powrprof.SetSuspendState(0, 1, 0)
        except Exception as exc:
            return f"Could not sleep: {exc}"
        self.asleep = True
        self.log.record("sleep")
        return "Putting the PC to sleep."

    def shutdown(self, restart: bool = False) -> str:
        flag = "/r" if restart else "/s"
        subprocess.Popen(["shutdown", flag, "/t", "5"], shell=False)
        self.log.record("restart" if restart else "shutdown")
        return "Restarting the PC in 5 seconds." if restart else "Shutting down the PC in 5 seconds."

    def screenshot(self) -> str:
        try:
            from PIL import ImageGrab

            image = ImageGrab.grab()
            path = screenshots_dir() / f"nova-{dt.datetime.now().strftime('%Y%m%d-%H%M%S')}.png"
            image.save(path)
            self.log.record("screenshot", path=str(path))
            return str(path)
        except Exception as exc:
            logger.warning("Screenshot failed: %s", exc)
            return super().screenshot()

    def read_clipboard(self) -> str:
        try:
            import pyperclip

            self.clipboard = pyperclip.paste() or ""
        except Exception:
            try:
                from PyQt6.QtWidgets import QApplication

                app = QApplication.instance()
                if app is not None:
                    self.clipboard = app.clipboard().text()
            except Exception:
                pass
        self.log.record("read_clipboard")
        return self.clipboard

    def write_clipboard(self, text: str) -> str:
        self.clipboard = text
        try:
            import pyperclip

            pyperclip.copy(text)
        except Exception:
            try:
                from PyQt6.QtWidgets import QApplication

                app = QApplication.instance()
                if app is not None:
                    app.clipboard().setText(text)
            except Exception as exc:
                return f"Could not write clipboard: {exc}"
        self.log.record("write_clipboard", text=text)
        return "Copied to the clipboard."

    def type_text(self, text: str) -> str:
        try:
            from pynput.keyboard import Controller

            Controller().type(text)
        except Exception as exc:
            logger.warning("Typing via pynput failed: %s", exc)
            return f"Could not type into the active window: {exc}"
        self.typed.append(text)
        self.log.record("type_text", text=text)
        return f"Typed {len(text)} characters."

    def notify(self, title: str, message: str) -> str:
        self.notifications.append((title, message))
        self.log.record("notify", title=title, message=message)
        try:
            from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

            app = QApplication.instance()
            if app is not None:
                tray = getattr(app, "_nova_tray", None)
                if isinstance(tray, QSystemTrayIcon):
                    tray.showMessage(title, message, QSystemTrayIcon.MessageIcon.Information, 5000)
                    return "Notification sent."
        except Exception:
            pass
        try:
            subprocess.Popen(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    (
                        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null; "
                        f"Write-Output '{title}: {message}'"
                    ),
                ],
                shell=False,
            )
        except OSError:
            pass
        return "Notification sent."

    def run_shell(self, command: str) -> str:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
        )
        output = (completed.stdout or "") + (completed.stderr or "")
        self.log.record("run_shell", command=command, code=completed.returncode)
        return output.strip() or f"Command finished with code {completed.returncode}."


_CONTROLLER: SystemController | None = None


def get_system_controller(force_mock: bool | None = None) -> SystemController:
    global _CONTROLLER
    if force_mock is True or (force_mock is None and not is_windows()):
        if not isinstance(_CONTROLLER, MockSystemController) or isinstance(
            _CONTROLLER, WindowsSystemController
        ):
            _CONTROLLER = MockSystemController()
        return _CONTROLLER
    if _CONTROLLER is None or not isinstance(_CONTROLLER, WindowsSystemController):
        _CONTROLLER = WindowsSystemController()
    return _CONTROLLER


def reset_system_controller() -> None:
    global _CONTROLLER
    _CONTROLLER = None
