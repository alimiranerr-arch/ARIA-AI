"""Evidence-grounded lesson packet and response validator.

This module does not call an AI model or claim that ARIA learned anything. It
prepares timestamped transcript evidence for a future analyzer and rejects
lesson claims that cannot be traced to the supplied caption text.
"""
from __future__ import annotations

from typing import Any


def build_analysis_packet(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a provenance-preserving packet from transcript JSONL records."""
    if not records:
        raise ValueError("At least one transcript record is required")
    first = records[0]
    required = ("source_id", "source_url", "language")
    if any(not str(first.get(key, "")).strip() for key in required):
        raise ValueError("Transcript provenance is incomplete")
    identity = tuple(first[key] for key in required)
    segments = []
    for record in records:
        if tuple(record.get(key) for key in required) != identity:
            raise ValueError("All records must belong to the same source and language")
        if record.get("approved_for_training") is not False:
            raise ValueError("Only review-only transcript records may enter this packet")
        if record.get("review_status") != "pending":
            raise ValueError("Transcript records must remain pending review")
        start, end = record.get("start_ms"), record.get("end_ms")
        text = record.get("text")
        if not isinstance(start, int) or not isinstance(end, int) or end < start:
            raise ValueError("Invalid transcript segment timestamps")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Transcript segment text is required")
        segment = {"start_ms": start, "end_ms": end, "text": text}
        cues = record.get("cues")
        if cues is not None:
            if not isinstance(cues, list) or not cues:
                raise ValueError("Cue evidence must be a non-empty list")
            clean_cues = []
            for cue in cues:
                if not isinstance(cue, dict):
                    raise ValueError("Each cue must be an object")
                cue_start, cue_end, cue_text = cue.get("start_ms"), cue.get("end_ms"), cue.get("text")
                if (not isinstance(cue_start, int) or not isinstance(cue_end, int)
                        or cue_start < start or cue_end > end or cue_end < cue_start
                        or not isinstance(cue_text, str) or not cue_text.strip()):
                    raise ValueError("Invalid cue evidence")
                clean_cues.append({"start_ms": cue_start, "end_ms": cue_end, "text": cue_text})
            segment["cues"] = clean_cues
        segments.append(segment)
    segments.sort(key=lambda item: (item["start_ms"], item["end_ms"]))
    return {
        "packet_version": 1,
        "source_id": identity[0],
        "source_url": identity[1],
        "language": identity[2],
        "segments": segments,
        "analysis_status": "not_run",
        "training_approval": False,
    }


def validate_lesson_response(
    packet: dict[str, Any], response: dict[str, Any]
) -> dict[str, Any]:
    """Validate analyzer output and ensure each claim cites exact transcript evidence."""
    if packet.get("analysis_status") != "not_run" or packet.get("training_approval") is not False:
        raise ValueError("Packet is not eligible for first-pass analysis")
    segments = packet.get("segments")
    if not isinstance(segments, list) or not segments:
        raise ValueError("Packet has no transcript evidence")
    for field in ("concepts", "examples", "exercises", "uncertainties"):
        if not isinstance(response.get(field), list):
            raise ValueError(f"{field} must be a list")

    evidence_index = []
    for segment in segments:
        cues = segment.get("cues")
        if cues:
            evidence_index.extend(
                (cue["start_ms"], cue["end_ms"], cue["text"]) for cue in cues
            )
        else:
            evidence_index.append((segment["start_ms"], segment["end_ms"], segment["text"]))

    def check_evidence(items: list[dict[str, Any]], owner: str) -> None:
        for item in items:
            refs = item.get("evidence")
            if not isinstance(refs, list) or not refs:
                raise ValueError(f"{owner} item requires evidence")
            for ref in refs:
                start, end, quote = ref.get("start_ms"), ref.get("end_ms"), ref.get("quote")
                if not isinstance(start, int) or not isinstance(end, int) or end < start:
                    raise ValueError("Evidence timestamps are invalid")
                if not isinstance(quote, str) or not quote.strip():
                    raise ValueError("Evidence quote is required")
                supported = any(
                    seg_start <= start <= end <= seg_end and quote in text
                    for seg_start, seg_end, text in evidence_index
                )
                if not supported:
                    raise ValueError("Evidence quote or timestamps do not match the transcript")

    for item in response["concepts"]:
        if not str(item.get("name", "")).strip() or not str(item.get("explanation", "")).strip():
            raise ValueError("Each concept needs a name and explanation")
    check_evidence(response["concepts"], "Concept")
    for item in response["examples"]:
        if not str(item.get("code", "")).strip() or not str(item.get("explanation", "")).strip():
            raise ValueError("Each example needs code and an explanation")
    check_evidence(response["examples"], "Example")
    for item in response["exercises"]:
        if not str(item.get("prompt", "")).strip() or not str(item.get("expected_outcome", "")).strip():
            raise ValueError("Each exercise needs a prompt and expected outcome")
    check_evidence(response["exercises"], "Exercise")
    for item in response["uncertainties"]:
        if not str(item.get("claim", "")).strip() or not str(item.get("reason", "")).strip():
            raise ValueError("Each uncertainty needs a claim and reason")

    return {
        "source_id": packet["source_id"],
        "source_url": packet["source_url"],
        "language": packet["language"],
        "concepts": response["concepts"],
        "examples": response["examples"],
        "exercises": response["exercises"],
        "uncertainties": response["uncertainties"],
        "review_status": "pending",
        "approved_for_training": False,
        "learning_claim": "none",
    }
