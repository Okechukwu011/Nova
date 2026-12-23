"""Timers, reminders, and notes."""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Callable

from nova.platform.system import SystemController


NotifyFn = Callable[[str, str], None]


@dataclass
class TimerItem:
    id: str
    label: str
    fire_at: float
    kind: str
    cancelled: bool = False


class ProductivityHub:
    def __init__(self, controller: SystemController, notify: NotifyFn | None = None) -> None:
        self.controller = controller
        self.notify = notify or (lambda title, message: controller.notify(title, message))
        self.timers: dict[str, TimerItem] = {}
        self._lock = threading.Lock()

    def set_timer(self, seconds: float, label: str = "Timer") -> str:
        seconds = max(1.0, float(seconds))
        item = TimerItem(id=uuid.uuid4().hex[:8], label=label or "Timer", fire_at=time.time() + seconds, kind="timer")
        with self._lock:
            self.timers[item.id] = item
        thread = threading.Thread(target=self._wait_and_fire, args=(item,), daemon=True)
        thread.start()
        return f"Timer '{item.label}' set for {int(seconds)} seconds."

    def set_reminder(self, seconds: float, message: str) -> str:
        seconds = max(1.0, float(seconds))
        item = TimerItem(
            id=uuid.uuid4().hex[:8],
            label=message or "Reminder",
            fire_at=time.time() + seconds,
            kind="reminder",
        )
        with self._lock:
            self.timers[item.id] = item
        thread = threading.Thread(target=self._wait_and_fire, args=(item,), daemon=True)
        thread.start()
        return f"I'll remind you in {int(seconds)} seconds: {item.label}"

    def cancel(self, timer_id: str) -> str:
        with self._lock:
            item = self.timers.get(timer_id)
            if not item:
                return "I couldn't find that timer."
            item.cancelled = True
        return f"Cancelled {item.label}."

    def list_timers(self) -> str:
        with self._lock:
            active = [t for t in self.timers.values() if not t.cancelled and t.fire_at > time.time()]
        if not active:
            return "No active timers."
        parts = [f"{t.label} ({int(max(0, t.fire_at - time.time()))}s)" for t in active]
        return "Active: " + ", ".join(parts)

    def _wait_and_fire(self, item: TimerItem) -> None:
        delay = max(0.0, item.fire_at - time.time())
        deadline = time.time() + delay
        while time.time() < deadline:
            if item.cancelled:
                return
            time.sleep(min(0.2, deadline - time.time()))
        if item.cancelled:
            return
        title = "Nova reminder" if item.kind == "reminder" else "Nova timer"
        self.notify(title, item.label)
