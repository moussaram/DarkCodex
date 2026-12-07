"""Lightweight, deterministic conversation-intent classification shared by CLI and API.

This module does not generate answers. It only distinguishes brief social turns
from work requests so the caller can avoid injecting unrelated project context.
"""
from __future__ import annotations

import re
import unicodedata


def _normalize(text: str) -> str:
    value = unicodedata.normalize("NFKD", str(text or "").lower())
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = value.replace("’", "'")
    value = re.sub(r"[^a-z0-9']+", " ", value)
    value = value.replace("'", " ")
    return re.sub(r"\s+", " ", value).strip()


_AVAILABILITY_PATTERNS = (
    r"\b(?:tu|vous) (?:es|etes) la\b",
    r"\b(?:t|vous) es disponible\b",
    r"\btu es toujours la\b",
    r"\b(?:tu|vous) m entends\b",
    r"\b(?:on|nous) peut parler\b",
    r"\btu peux me parler\b",
    r"\btu es present\b",
    r"\btu reponds\b",
)

_GREETING_ONLY = {
    "salut", "bonjour", "bonsoir", "coucou", "hello", "hi", "hey",
    "good morning", "good afternoon", "good evening",
    "salut pote", "salut mon pote", "bonjour pote",
}

_SMALL_TALK = {
    "ca va", "comment ca va", "comment vas tu", "tu vas bien",
    "comment allez vous", "ca roule", "quoi de neuf",
    "merci", "merci beaucoup", "bonne nuit", "a bientot", "a plus",
}


def classify_conversation_intent(text: str) -> str:
    """Return availability_check, greeting, small_talk, or task."""
    normalized = _normalize(text)
    if not normalized:
        return "task"
    if any(re.search(pattern, normalized) for pattern in _AVAILABILITY_PATTERNS):
        return "availability_check"
    if normalized in _GREETING_ONLY:
        return "greeting"
    if normalized in _SMALL_TALK:
        return "small_talk"
    return "task"
