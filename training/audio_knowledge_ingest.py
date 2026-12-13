"""Turn explicitly selected local WAV transcripts into review-only learning records.

This adapter reuses the local ASR provider and the evidence-linked knowledge store.
It never grants training approval; accepted content and rights require separate review.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from aria.agent_audio import AudioTranscriber
from aria.agent_kernel import PermissionTier, ToolRegistry, ToolSpec
from training.video_knowledge_store import VideoKnowledgeStore


class AudioKnowledgeIngestError(ValueError):
    """Invalid audio learning-ingestion request."""


class AudioKnowledgeIngestor:
    def __init__(self, transcriber: AudioTranscriber, store: VideoKnowledgeStore) -> None:
        if not isinstance(transcriber, AudioTranscriber):
            raise TypeError("transcriber must be an AudioTranscriber")
        if not isinstance(store, VideoKnowledgeStore):
            raise TypeError("store must be a VideoKnowledgeStore")
        if transcriber.root != store.root:
            raise ValueError("Audio transcriber and knowledge store must share a workspace")
        self.transcriber = transcriber
        self.store = store

    def ingest(
        self, relative_path: str, *, domain: str = "general", title: str = ""
    ) -> dict[str, Any]:
        if domain not in {"general", "programming", "blender"}:
            raise AudioKnowledgeIngestError("domain must be general, programming, or blender")
        if not isinstance(title, str) or len(title) > 240:
            raise AudioKnowledgeIngestError("title must be at most 240 characters")
        result = self.transcriber.transcribe(relative_path)
        if result.get("status") != "completed" or not result.get("transcription_performed"):
            return {
                "status": result.get("status", "unavailable"),
                "records_inserted": 0,
                "approved_for_training": False,
                "model_weights_updated": False,
                "note": "No learning record was created because transcription did not complete.",
            }
        segments = result.get("timestamped_segments")
        if not segments:
            transcript = result.get("transcript")
            if not isinstance(transcript, str) or not transcript.strip():
                raise AudioKnowledgeIngestError("Completed transcription contains no usable text")
            segments = [{"start_seconds": 0.0, "end_seconds": result["duration_seconds"], "text": transcript}]
        path = self.transcriber._resolve_audio(relative_path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        source_id = "local-audio:" + digest
        source_title = title.strip() or Path(relative_path).name
        records = []
        for index, segment in enumerate(segments[:2000]):
            text = segment["text"].strip()
            if not text:
                continue
            start = float(segment["start_seconds"])
            records.append({
                "event_index": index,
                "timestamp_seconds": start,
                "title": source_title,
                "summary": text[:4000],
                "search_text": text[:16000],
                "visual_evidence": [],
                "audio_evidence": [index],
                "ocr_evidence": [],
                "media_kind": "audio",
                "segment_end_seconds": float(segment["end_seconds"]),
                "transcript_language": getattr(self.transcriber.transcriber, "last_language", None),
            })
        if not records:
            raise AudioKnowledgeIngestError("No non-empty transcript segments were produced")
        stored = self.store.add_records(
            records,
            domain=domain,
            source_id=source_id,
            source_ref="local://audio/" + digest,
        )
        return {
            "status": "stored",
            "source_id": source_id,
            "duration_seconds": result["duration_seconds"],
            "records_inserted": stored["inserted"],
            "duplicates_skipped": stored["duplicates_skipped"],
            "review_status": "pending",
            "approved_for_training": False,
            "model_weights_updated": False,
            "note": "Transcript segments are evidence-linked review candidates; training requires separate human content and rights approval.",
        }

    def register(self, registry: ToolRegistry) -> None:
        registry.register(ToolSpec(
            "audio.ingest_learning_wav",
            lambda args: self.ingest(
                args["path"], domain=args.get("domain", "general"),
                title=args.get("title", ""),
            ),
            PermissionTier.WORKSPACE,
            "Transcribe a selected workspace WAV and store timestamped audio evidence as pending learning records; never approves training.",
            argument_types={"path": str, "domain": str, "title": str},
            required_arguments=("path",),
            max_argument_bytes=4096,
            max_result_bytes=32768,
        ))
