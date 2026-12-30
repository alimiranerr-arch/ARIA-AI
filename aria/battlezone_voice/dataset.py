"""Rights-aware dataset manifest contracts for BattleZ0ne voice assets.

This module validates metadata only. It does not read audio files, verify hashes
against disk, synthesize speech, or train a model.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Iterable


_LANGUAGE_TAG = re.compile(r"^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$")
_IDENTIFIER = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
_SHA256 = re.compile(r"^[a-fA-F0-9]{64}$")
_ALLOWED_FORMATS = frozenset({"wav", "flac", "ogg"})
_ALLOWED_SPLITS = frozenset({"train", "validation", "test"})


class VoiceDatasetError(ValueError):
    """Raised when a BattleZ0ne voice dataset manifest is invalid."""


@dataclass(frozen=True)
class VoiceDatasetRecord:
    asset_id: str
    relative_path: str
    sha256: str
    speaker_id: str
    voice_profile_id: str
    language: str
    duration_seconds: float
    sample_rate_hz: int
    channels: int
    audio_format: str
    split: str
    consent_to_train: bool
    consent_to_commercial_use: bool
    license_id: str

    def validate(self) -> "VoiceDatasetRecord":
        for field_name, value in (
            ("asset_id", self.asset_id),
            ("speaker_id", self.speaker_id),
            ("voice_profile_id", self.voice_profile_id),
        ):
            if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
                raise VoiceDatasetError(f"{field_name} must be a stable identifier.")

        if not isinstance(self.relative_path, str) or not self.relative_path.strip():
            raise VoiceDatasetError("relative_path must be a non-empty relative path.")
        normalized = self.relative_path.replace("\\", "/")
        if normalized.startswith("/") or re.match(r"^[A-Za-z]:", normalized):
            raise VoiceDatasetError("absolute asset paths are not allowed.")
        if any(part in {".", ".."} for part in normalized.split("/")):
            raise VoiceDatasetError("asset paths must not contain dot traversal segments.")

        if not isinstance(self.sha256, str) or not _SHA256.fullmatch(self.sha256):
            raise VoiceDatasetError("sha256 must contain exactly 64 hexadecimal characters.")
        if not isinstance(self.language, str) or not _LANGUAGE_TAG.fullmatch(self.language):
            raise VoiceDatasetError("language must be a valid language tag.")
        if isinstance(self.duration_seconds, bool) or not isinstance(self.duration_seconds, (int, float)):
            raise VoiceDatasetError("duration_seconds must be a positive number.")
        if not math.isfinite(float(self.duration_seconds)) or not 0 < float(self.duration_seconds) <= 1200:
            raise VoiceDatasetError("duration_seconds must be greater than 0 and at most 1200.")
        if isinstance(self.sample_rate_hz, bool) or not isinstance(self.sample_rate_hz, int) or self.sample_rate_hz < 8000:
            raise VoiceDatasetError("sample_rate_hz must be an integer of at least 8000.")
        if isinstance(self.channels, bool) or not isinstance(self.channels, int) or self.channels not in (1, 2):
            raise VoiceDatasetError("channels must be 1 or 2.")
        if not isinstance(self.audio_format, str) or self.audio_format.lower() not in _ALLOWED_FORMATS:
            raise VoiceDatasetError("audio_format must be wav, flac, or ogg.")
        if not isinstance(self.split, str) or self.split not in _ALLOWED_SPLITS:
            raise VoiceDatasetError("split must be train, validation, or test.")
        if self.consent_to_train is not True:
            raise VoiceDatasetError("explicit consent to model training is required.")
        if self.consent_to_commercial_use is not True:
            raise VoiceDatasetError("explicit consent to commercial use is required.")
        if not isinstance(self.license_id, str) or not self.license_id.strip():
            raise VoiceDatasetError("license_id must identify the applicable licence.")
        return self


@dataclass(frozen=True)
class VoiceDatasetManifest:
    dataset_id: str
    version: str
    records: tuple[VoiceDatasetRecord, ...]

    def validate(self) -> "VoiceDatasetManifest":
        if not isinstance(self.dataset_id, str) or not _IDENTIFIER.fullmatch(self.dataset_id):
            raise VoiceDatasetError("dataset_id must be a stable identifier.")
        if not isinstance(self.version, str) or not self.version.strip():
            raise VoiceDatasetError("version must be a non-empty string.")
        if not isinstance(self.records, tuple) or not self.records:
            raise VoiceDatasetError("records must be a non-empty tuple.")
        seen_ids: set[str] = set()
        seen_paths: set[str] = set()
        for record in self.records:
            record.validate()
            normalized_path = record.relative_path.replace("\\", "/").casefold()
            if record.asset_id in seen_ids:
                raise VoiceDatasetError(f"duplicate asset_id: {record.asset_id}")
            if normalized_path in seen_paths:
                raise VoiceDatasetError(f"duplicate asset path: {record.relative_path}")
            seen_ids.add(record.asset_id)
            seen_paths.add(normalized_path)
        return self


def validate_voice_dataset(records: Iterable[VoiceDatasetRecord], *, dataset_id: str, version: str) -> VoiceDatasetManifest:
    """Build and validate a manifest from a finite iterable of records."""
    manifest = VoiceDatasetManifest(dataset_id=dataset_id, version=version, records=tuple(records))
    return manifest.validate()
