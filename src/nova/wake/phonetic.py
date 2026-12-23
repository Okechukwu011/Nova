"""Phonetic / fuzzy matching for the configurable wake phrase."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

_NON_ALNUM = re.compile(r"[^a-z0-9\s]+")
_SPACES = re.compile(r"\s+")

# Lightweight English folding so "hey novah" still matches "hey nova".
_REPLACEMENTS = (
    ("ph", "f"),
    ("ck", "k"),
    ("qu", "kw"),
    ("tion", "shun"),
    ("ough", "o"),
    ("augh", "af"),
)


def normalize_text(text: str) -> str:
    value = (text or "").lower().strip()
    value = _NON_ALNUM.sub(" ", value)
    value = _SPACES.sub(" ", value).strip()
    return value


def phonetic_fold(text: str) -> str:
    value = normalize_text(text)
    for src, dst in _REPLACEMENTS:
        value = value.replace(src, dst)
    value = value.replace("novah", "nova").replace("novaa", "nova")
    value = value.replace("hay ", "hey ").replace("hi nova", "hey nova")
    value = value.replace("he nova", "hey nova")
    return value


def wake_aliases(phrase: str) -> list[str]:
    base = phonetic_fold(phrase)
    aliases = {base, normalize_text(phrase)}
    if base.startswith("hey "):
        rest = base[4:]
        aliases.update({f"hay {rest}", f"hi {rest}", f"hey{rest}", rest, f"ok {rest}"})
    if "nova" in base:
        aliases.update({"hey nova", "hay nova", "hi nova", "hey novah", "nova"})
    return sorted(a for a in aliases if a)


def similarity(a: str, b: str) -> float:
    left = phonetic_fold(a)
    right = phonetic_fold(b)
    if not left or not right:
        return 0.0
    if left == right:
        return 1.0
    return SequenceMatcher(None, left, right).ratio()


def phrase_in_transcript(transcript: str, phrase: str, threshold: float = 0.78) -> tuple[bool, float]:
    text = phonetic_fold(transcript)
    target = phonetic_fold(phrase)
    if not text or not target:
        return False, 0.0
    if target in text:
        return True, 1.0
    best = 0.0
    for alias in wake_aliases(phrase):
        if alias and alias in text:
            return True, 1.0
        best = max(best, similarity(text, alias))
        # Sliding window over transcript tokens.
        tokens = text.split()
        alias_tokens = alias.split()
        width = max(1, len(alias_tokens))
        for i in range(0, max(1, len(tokens) - width + 1)):
            window = " ".join(tokens[i : i + width])
            best = max(best, similarity(window, alias))
            if i + width < len(tokens):
                window2 = " ".join(tokens[i : i + width + 1])
                best = max(best, similarity(window2, alias))
    return best >= threshold, float(best)
