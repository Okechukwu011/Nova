"""Assistant state machine for wake, verify, listen, think, and speak."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Callable


class AssistantState(str, Enum):
    IDLE = "idle"
    LISTENING = "listening"
    VERIFYING = "verifying"
    CAPTURING = "capturing"
    THINKING = "thinking"
    SPEAKING = "speaking"
    PAUSED = "paused"
    REJECTED = "rejected"
    ERROR = "error"


ALLOWED: dict[AssistantState, set[AssistantState]] = {
    AssistantState.IDLE: {
        AssistantState.LISTENING,
        AssistantState.VERIFYING,
        AssistantState.CAPTURING,
        AssistantState.PAUSED,
        AssistantState.ERROR,
    },
    AssistantState.LISTENING: {
        AssistantState.VERIFYING,
        AssistantState.CAPTURING,
        AssistantState.IDLE,
        AssistantState.PAUSED,
        AssistantState.REJECTED,
        AssistantState.ERROR,
    },
    AssistantState.VERIFYING: {
        AssistantState.CAPTURING,
        AssistantState.REJECTED,
        AssistantState.IDLE,
        AssistantState.PAUSED,
        AssistantState.ERROR,
    },
    AssistantState.CAPTURING: {
        AssistantState.THINKING,
        AssistantState.IDLE,
        AssistantState.PAUSED,
        AssistantState.SPEAKING,
        AssistantState.ERROR,
    },
    AssistantState.THINKING: {
        AssistantState.SPEAKING,
        AssistantState.IDLE,
        AssistantState.CAPTURING,
        AssistantState.PAUSED,
        AssistantState.ERROR,
    },
    AssistantState.SPEAKING: {
        AssistantState.IDLE,
        AssistantState.CAPTURING,
        AssistantState.LISTENING,
        AssistantState.PAUSED,
        AssistantState.THINKING,
        AssistantState.ERROR,
    },
    AssistantState.PAUSED: {AssistantState.IDLE, AssistantState.LISTENING, AssistantState.ERROR},
    AssistantState.REJECTED: {AssistantState.IDLE, AssistantState.LISTENING, AssistantState.PAUSED},
    AssistantState.ERROR: {AssistantState.IDLE, AssistantState.PAUSED, AssistantState.LISTENING},
}


Listener = Callable[[AssistantState, AssistantState], None]


@dataclass
class AssistantStateMachine:
    state: AssistantState = AssistantState.IDLE
    history: list[AssistantState] = field(default_factory=list)
    listeners: list[Listener] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.history:
            self.history.append(self.state)

    def on_change(self, listener: Listener) -> None:
        self.listeners.append(listener)

    def can_transition(self, new_state: AssistantState) -> bool:
        if new_state == self.state:
            return True
        return new_state in ALLOWED.get(self.state, set())

    def transition(self, new_state: AssistantState) -> AssistantState:
        if new_state == self.state:
            return self.state
        if not self.can_transition(new_state):
            raise ValueError(f"Illegal transition {self.state.value} -> {new_state.value}")
        old = self.state
        self.state = new_state
        self.history.append(new_state)
        for listener in list(self.listeners):
            listener(old, new_state)
        return self.state

    def pause(self) -> AssistantState:
        if self.state != AssistantState.PAUSED:
            if AssistantState.PAUSED in ALLOWED.get(self.state, set()) or self.state == AssistantState.PAUSED:
                return self.transition(AssistantState.PAUSED)
            # Force pause from any state for the tray mute control.
            old = self.state
            self.state = AssistantState.PAUSED
            self.history.append(self.state)
            for listener in list(self.listeners):
                listener(old, self.state)
        return self.state

    def resume(self) -> AssistantState:
        if self.state == AssistantState.PAUSED:
            return self.transition(AssistantState.LISTENING)
        return self.state

    def reset(self) -> AssistantState:
        old = self.state
        self.state = AssistantState.IDLE
        self.history.append(self.state)
        if old != self.state:
            for listener in list(self.listeners):
                listener(old, self.state)
        return self.state
