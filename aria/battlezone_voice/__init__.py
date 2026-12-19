"""BattleZ0ne-only contracts for expressive multilingual voice generation.

This package validates game dialogue metadata. It does not synthesize audio.
It is intentionally separate from ARIA's general assistant voice features.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re
from typing import Iterable


EMOTIONS = frozenset({
    "neutral", "confident", "excited", "surprised", "worried",
    "frustrated", "sad", "relieved", "amused",
})
DELIVERIES = frozenset({
    "conversational", "command", "whisper", "shout",
    "breathless", "calm", "radio",
})
_LANGUAGE_TAG = re.compile(r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
_IDENTIFIER = re.compile(r"^[a-zA-Z][a-zA-Z0-9_.-]{0,63}$")


class VoiceContractError(ValueError):
    """Raised when BattleZ0ne voice metadata is invalid."""


@dataclass(frozen=True)
class DialogueEvent:
    character_id: str
    language: str
    text: str
    emotion: str = "neutral"
    intensity: float = 0.5
    delivery: str = "conversational"
    context: str = "gameplay"
    radio_profile: str | None = None

    def validate(self) -> "DialogueEvent":
        if not isinstance(self.character_id, str) or not _IDENTIFIER.fullmatch(self.character_id):
            raise VoiceContractError("character_id must be a stable identifier.")
        if not isinstance(self.language, str) or not _LANGUAGE_TAG.fullmatch(self.language):
            raise VoiceContractError("language must be a BCP-47-like language tag.")
        if not isinstance(self.text, str) or not self.text.strip():
            raise VoiceContractError("text must be a non-empty string.")
        if len(self.text) > 2000:
            raise VoiceContractError("text exceeds the 2000-character event limit.")
        if any(ord(char) < 32 and char not in ("\\t", "\\n", "\\r") for char in self.text):
            raise VoiceContractError("text contains unsupported control characters.")
        if not isinstance(self.emotion, str) or self.emotion not in EMOTIONS:
            raise VoiceContractError(f"unsupported emotion: {self.emotion!r}")
        if not isinstance(self.delivery, str) or self.delivery not in DELIVERIES:
            raise VoiceContractError(f"unsupported delivery: {self.delivery!r}")
        if isinstance(self.intensity, bool) or not isinstance(self.intensity, (int, float)):
            raise VoiceContractError("intensity must be a number from 0.0 to 1.0.")
        if not 0.0 <= float(self.intensity) <= 1.0:
            raise VoiceContractError("intensity must be a number from 0.0 to 1.0.")
        if not isinstance(self.context, str) or not self.context.strip() or len(self.context) > 100:
            raise VoiceContractError("context must be a short non-empty string.")
        if self.radio_profile is not None:
            if not isinstance(self.radio_profile, str) or not _IDENTIFIER.fullmatch(self.radio_profile):
                raise VoiceContractError("radio_profile must be a stable identifier or None.")
        return self


@dataclass(frozen=True)
class VoiceProfile:
    character_id: str
    profile_id: str
    languages: tuple[str, ...]
    description: str = ""

    def validate(self) -> "VoiceProfile":
        if not isinstance(self.character_id, str) or not _IDENTIFIER.fullmatch(self.character_id):
            raise VoiceContractError("profile character_id must be a stable identifier.")
        if not isinstance(self.profile_id, str) or not _IDENTIFIER.fullmatch(self.profile_id):
            raise VoiceContractError("profile_id must be a stable identifier.")
        if not isinstance(self.languages, tuple) or not self.languages:
            raise VoiceContractError("a voice profile must declare at least one language.")
        if any(not isinstance(tag, str) or not _LANGUAGE_TAG.fullmatch(tag) for tag in self.languages):
            raise VoiceContractError("all profile languages must be valid language tags.")
        if len(set(self.languages)) != len(self.languages):
            raise VoiceContractError("profile languages must not contain duplicates.")
        if not isinstance(self.description, str):
            raise VoiceContractError("description must be a string.")
        return self


class VoiceRegistry:
    """In-memory registry for original BattleZ0ne character voice profiles."""

    def __init__(self, profiles: Iterable[VoiceProfile] = ()) -> None:
        self._profiles: dict[str, VoiceProfile] = {}
        for profile in profiles:
            self.register(profile)

    def register(self, profile: VoiceProfile) -> None:
        profile.validate()
        if profile.character_id in self._profiles:
            raise VoiceContractError(f"voice profile already registered: {profile.character_id}")
        self._profiles[profile.character_id] = profile

    def get(self, character_id: str) -> VoiceProfile:
        try:
            return self._profiles[character_id]
        except KeyError as exc:
            raise VoiceContractError(f"unknown BattleZ0ne character: {character_id}") from exc

    def supports_language(self, character_id: str, language: str) -> bool:
        return language in self.get(character_id).languages

    def list_character_ids(self) -> tuple[str, ...]:
        return tuple(sorted(self._profiles))


def cache_key(event: DialogueEvent, *, model_version: str) -> str:
    """Return a stable SHA-256 key for identical synthesis inputs."""
    event.validate()
    if not isinstance(model_version, str) or not model_version.strip():
        raise VoiceContractError("model_version must be a non-empty string.")
    payload = {
        "character_id": event.character_id,
        "language": event.language,
        "text": event.text,
        "emotion": event.emotion,
        "intensity": float(event.intensity),
        "delivery": event.delivery,
        "context": event.context,
        "radio_profile": event.radio_profile,
        "model_version": model_version,
        "scope": "battlezone-only",
    }
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()
