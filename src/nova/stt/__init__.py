"""Speech-to-text backends."""

from nova.stt.router import SpeechToText, create_stt

__all__ = ["SpeechToText", "create_stt"]
