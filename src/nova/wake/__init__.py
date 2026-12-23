"""Wake-word detection backends and pipeline."""

from nova.wake.detector import CompositeWakeDetector, WakeResult
from nova.wake.pipeline import AssistantState, WakePipeline
from nova.wake.state_machine import AssistantStateMachine

__all__ = [
    "AssistantState",
    "AssistantStateMachine",
    "CompositeWakeDetector",
    "WakePipeline",
    "WakeResult",
]
