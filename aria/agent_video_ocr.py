"""Bounded local Tesseract OCR for timestamped Blender video frames.

Tesseract must already be installed. This adapter only reads text from local
JPEG evidence frames; it does not interpret Blender operations.
"""
from __future__ import annotations

import csv
import io
import math
import os
from pathlib import Path
import re
import subprocess
from typing import Any, Sequence

MAX_FRAME_BYTES = 1 * 1024 * 1024
MAX_TSV_BYTES = 256 * 1024
MAX_WORDS_PER_FRAME = 250
MAX_WORDS_TOTAL = 12_000
MAX_TEXT_LENGTH = 256


class VideoOCRError(ValueError):
    """Raised when local OCR input or output is invalid."""


class TesseractVideoOCR:
    """Extract word-level text, confidence, bounding boxes and frame timestamps."""

    def __init__(
        self,
        workspace: str | os.PathLike[str],
        *,
        executable: str = "tesseract",
        languages: str = "eng+tur",
        timeout_seconds: int = 20,
        min_confidence: float = 30.0,
    ) -> None:
        root = Path(workspace).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise NotADirectoryError("OCR workspace must be a directory")
        if not isinstance(executable, str) or not executable:
            raise ValueError("Tesseract executable must be a non-empty string")
        if not isinstance(languages, str) or not re.fullmatch(r"[A-Za-z0-9_+.-]{1,64}", languages):
            raise ValueError("OCR languages must be a simple Tesseract language list")
        if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 120:
            raise ValueError("OCR timeout must be between 1 and 120 seconds")
        if (
            isinstance(min_confidence, bool)
            or not isinstance(min_confidence, (int, float))
            or not 0 <= min_confidence <= 100
        ):
            raise ValueError("min_confidence must be between 0 and 100")
        self.root = root
        self.executable = executable
        self.languages = languages
        self.timeout_seconds = timeout_seconds
        self.min_confidence = float(min_confidence)

    def _frame_path(self, relative_path: str) -> Path:
        if not isinstance(relative_path, str) or not relative_path or len(relative_path) > 512:
            raise VideoOCRError("A bounded workspace-relative JPEG path is required")
        if relative_path.startswith("/") or "\\" in relative_path or ":" in relative_path:
            raise VideoOCRError("OCR frame path must be workspace-relative")
        parts = relative_path.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            raise VideoOCRError("OCR frame path contains an unsafe component")
        cursor = self.root
        for part in parts:
            cursor = cursor / part
            if cursor.is_symlink():
                raise VideoOCRError("Symbolic links are not allowed for OCR frames")
        resolved = cursor.resolve(strict=True)
        try:
            resolved.relative_to(self.root)
        except ValueError as exc:
            raise VideoOCRError("OCR frame path escapes the workspace") from exc
        if not resolved.is_file() or resolved.suffix.lower() not in {".jpg", ".jpeg"}:
            raise VideoOCRError("OCR accepts local JPEG frames only")
        if resolved.stat().st_size > MAX_FRAME_BYTES:
            raise VideoOCRError("OCR frame exceeds the image size limit")
        return resolved

    def _read_frame(self, frame: dict[str, Any], frame_index: int) -> list[dict[str, Any]]:
        path = self._frame_path(frame.get("path"))
        timestamp = frame.get("timestamp_seconds")
        if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)):
            raise VideoOCRError("Frame timestamp must be numeric")
        timestamp = float(timestamp)
        if not math.isfinite(timestamp) or timestamp < 0:
            raise VideoOCRError("Frame timestamp must be finite and non-negative")
        try:
            completed = subprocess.run(
                [
                    self.executable, str(path), "stdout",
                    "-l", self.languages, "--psm", "11", "tsv",
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=False,
                timeout=self.timeout_seconds,
                shell=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise VideoOCRError("Local Tesseract OCR could not complete") from exc
        if completed.returncode != 0 or len(completed.stdout) > MAX_TSV_BYTES:
            raise VideoOCRError("Tesseract OCR failed or exceeded its output limit")
        try:
            reader = csv.DictReader(io.StringIO(completed.stdout.decode("utf-8")))
            observations: list[dict[str, Any]] = []
            for row in reader:
                text = (row.get("text") or "").strip()
                if not text:
                    continue
                try:
                    confidence = float(row["conf"])
                    left, top = int(row["left"]), int(row["top"])
                    width, height = int(row["width"]), int(row["height"])
                    image_width, image_height = int(row["image_width"]), int(row["image_height"])
                except (KeyError, TypeError, ValueError) as exc:
                    raise VideoOCRError("Tesseract returned malformed TSV data") from exc
                if (
                    not math.isfinite(confidence)
                    or confidence < self.min_confidence
                    or not 0 <= left < image_width
                    or not 0 <= top < image_height
                    or width <= 0 or height <= 0
                    or left + width > image_width
                    or top + height > image_height
                    or image_width <= 0 or image_height <= 0
                ):
                    continue
                observations.append({
                    "frame_index": frame_index,
                    "timestamp_seconds": timestamp,
                    "text": text[:MAX_TEXT_LENGTH],
                    "confidence": round(confidence / 100.0, 4),
                    "bbox_normalized": [
                        round(left / image_width, 5),
                        round(top / image_height, 5),
                        round(width / image_width, 5),
                        round(height / image_height, 5),
                    ],
                })
                if len(observations) >= MAX_WORDS_PER_FRAME:
                    break
            return observations
        except UnicodeDecodeError as exc:
            raise VideoOCRError("Tesseract output was not valid UTF-8") from exc

    def analyze_frames(self, frames: Sequence[dict[str, Any]]) -> dict[str, Any]:
        if not isinstance(frames, Sequence) or isinstance(frames, (str, bytes)) or not 1 <= len(frames) <= 600:
            raise VideoOCRError("Provide between 1 and 600 frame records")
        all_observations: list[dict[str, Any]] = []
        for index, frame in enumerate(frames):
            if not isinstance(frame, dict):
                raise VideoOCRError("Every OCR frame record must be an object")
            all_observations.extend(self._read_frame(frame, index))
            if len(all_observations) > MAX_WORDS_TOTAL:
                raise VideoOCRError("OCR observation count exceeded its global limit")
        return {
            "status": "completed",
            "engine": "tesseract",
            "language_config": self.languages,
            "frame_count": len(frames),
            "observation_count": len(all_observations),
            "observations": all_observations,
        }
