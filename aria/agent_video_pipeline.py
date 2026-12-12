"""High-level multi-domain local video analysis orchestration for Agent Mode.

Blender and programming lessons share media intake while retaining distinct
analysis domains. This module does not bundle or train any model.
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from aria.agent_audio import AudioTranscriber
from aria.agent_kernel import PermissionTier, ToolRegistry, ToolSpec
from aria.agent_video import VideoIntake
from aria.agent_video_analysis import VideoAnalyzer
from aria.agent_video_ocr import TesseractVideoOCR
from training.video_source_catalog import VideoSourceCatalog
from training.video_knowledge_store import VideoKnowledgeStore


def _question_focus_timestamps(
    question: str,
    segments: list[dict[str, Any]],
    *,
    max_timestamps: int = 12,
) -> list[float]:
    """Pick transcript moments sharing meaningful terms with the user's question."""
    if not isinstance(question, str) or not question.strip() or not segments:
        return []
    tokens = {
        token for token in re.findall(r"[\w+#.-]+", question.casefold())
        if len(token) >= 3
    }
    if not tokens:
        return []
    ranked: list[tuple[int, float]] = []
    for segment in segments:
        text = segment.get("text", "")
        if not isinstance(text, str):
            continue
        segment_tokens = set(
            re.findall(r"[\w+#.-]+", text.casefold())
        )
        score = len(tokens & segment_tokens)
        if score:
            start = segment.get("start_seconds")
            end = segment.get("end_seconds")
            if (
                isinstance(start, (int, float)) and not isinstance(start, bool)
                and isinstance(end, (int, float)) and not isinstance(end, bool)
            ):
                ranked.append((score, (float(start) + float(end)) / 2.0))
    ranked.sort(key=lambda item: (item[0], -item[1]), reverse=True)
    chosen: list[float] = []
    for _score, timestamp in ranked:
        if not any(abs(timestamp - prior) < 1.0 for prior in chosen):
            chosen.append(timestamp)
        if len(chosen) >= max_timestamps:
            break
    return sorted(chosen)


class BlenderVideoPipeline:
    """Compose media intake for Blender, programming, and general lessons."""

    def __init__(
        self,
        intake: VideoIntake,
        analyzer: VideoAnalyzer,
        *,
        audio_transcriber: AudioTranscriber | None = None,
        ocr: TesseractVideoOCR | None = None,
    ) -> None:
        if not isinstance(intake, VideoIntake):
            raise TypeError("intake must be a VideoIntake")
        if not isinstance(analyzer, VideoAnalyzer):
            raise TypeError("analyzer must be a VideoAnalyzer")
        if audio_transcriber is not None and not isinstance(audio_transcriber, AudioTranscriber):
            raise TypeError("audio_transcriber must be an AudioTranscriber")
        if audio_transcriber is not None and audio_transcriber.root != intake.root:
            raise ValueError("Video intake and audio transcription must share the same workspace")
        if ocr is not None and not isinstance(ocr, TesseractVideoOCR):
            raise TypeError("ocr must be a TesseractVideoOCR")
        if ocr is not None and ocr.root != intake.root:
            raise ValueError("Video intake and OCR must share the same workspace")
        self.intake = intake
        self.analyzer = analyzer
        self.audio_transcriber = audio_transcriber
        self.ocr = ocr
        self.source_catalog = VideoSourceCatalog(intake.root)
        self.knowledge_store = VideoKnowledgeStore(intake.root)

    @classmethod
    def with_local_ollama(
        cls,
        intake: VideoIntake,
        model: str,
        *,
        endpoint: str = "http://127.0.0.1:11434",
        timeout_seconds: float = 90,
        total_timeout_seconds: float = 1_800,
        audio_transcriber: AudioTranscriber | None = None,
        ocr: TesseractVideoOCR | None = None,
    ) -> "BlenderVideoPipeline":
        """Create a pipeline with an explicitly named, already-installed local vision model.

        This only wires the provider. It does not install, download, or verify the
        model; the first analysis request will fail clearly if Ollama/model is absent.
        """
        from aria.agent_ollama_video import OllamaLocalVideoProvider

        provider = OllamaLocalVideoProvider(
            intake.root,
            model,
            endpoint=endpoint,
            timeout_seconds=timeout_seconds,
            total_timeout_seconds=total_timeout_seconds,
        )
        return cls(
            intake,
            VideoAnalyzer(provider),
            audio_transcriber=audio_transcriber,
            ocr=ocr,
        )

    def analyze_file(
        self,
        relative_path: str,
        output_directory: str,
        *,
        interval_seconds: int = 2,
        max_frames: int = 300,
        user_question: str = "",
        domain: str = "blender",
    ) -> dict[str, Any]:
        if domain not in {"blender", "programming", "general"}:
            raise ValueError("domain must be blender, programming, or general")
        metadata = self.intake.probe(relative_path)
        transcript_segments: list[dict[str, Any]] = []
        transcript_status = "no_audio_stream"
        transcript_text = None
        audio_file = None

        if metadata.has_audio:
            audio_file = str(Path(output_directory) / "audio.wav")
            audio_result = self.intake.extract_audio(relative_path, audio_file)
            audio_file = audio_result["audio_file"]
            if self.audio_transcriber is None:
                transcript_status = "provider_not_configured"
            else:
                transcription = self.audio_transcriber.transcribe(audio_result["audio_file"])
                transcript_status = transcription["status"]
                transcript_text = transcription.get("transcript")
                if transcription.get("timestamps_available"):
                    transcript_segments = transcription.get("timestamped_segments") or []

        focus_timestamps = _question_focus_timestamps(
            user_question, transcript_segments
        )
        extracted = self.intake.extract_frames_scene_aware(
            relative_path,
            output_directory,
            interval_seconds=interval_seconds,
            max_frames=max_frames,
            focus_timestamps=focus_timestamps,
        )
        frames = extracted["frames"]
        ocr_result = (
            self.ocr.analyze_frames(frames)
            if self.ocr is not None
            else {"status": "provider_not_configured", "observations": [], "observation_count": 0}
        )
        request = self.analyzer.build_request(
            duration_seconds=metadata.duration_seconds,
            frame_paths=[frame["path"] for frame in frames],
            frame_timestamps=[frame["timestamp_seconds"] for frame in frames],
            frame_kinds=[frame.get("kind", "uniform") for frame in frames],
            transcript=transcript_segments,
            ocr_observations=ocr_result["observations"],
            user_question=user_question,
            domain=domain,
        )
        analysis = self.analyzer.analyze(request)
        knowledge_storage = {
            "status": "not_stored",
            "inserted": 0,
            "duplicates_skipped": 0,
            "approved_for_training": False,
        }
        if analysis.get("analysis_performed") and analysis.get("knowledge_records"):
            knowledge_storage = self.knowledge_store.add_records(
                analysis["knowledge_records"],
                domain=domain,
                source_id=f"local-video:{relative_path}",
                source_ref=relative_path,
            )
        return {
            "status": "completed" if analysis.get("analysis_performed") else "preprocessed",
            "source": relative_path,
            "duration_seconds": metadata.duration_seconds,
            "video_metadata": {
                "width": metadata.width,
                "height": metadata.height,
                "video_codec": metadata.video_codec,
                "audio_codec": metadata.audio_codec,
                "has_audio": metadata.has_audio,
            },
            "frame_count": extracted["frame_count"],
            "sampling_interval_seconds": extracted["interval_seconds"],
            "requested_interval_seconds": extracted["requested_interval_seconds"],
            "sampling_strategy": extracted.get("sampling_strategy", "uniform"),
            "scene_frames_added": extracted.get("scene_frames_added", 0),
            "question_focus_frames_added": extracted.get("question_focus_frames_added", 0),
            "question_focus_timestamps": extracted.get("question_focus_timestamps", []),
            "frame_directory": extracted["output_directory"],
            "audio_file": audio_file,
            "transcription_status": transcript_status,
            "transcription_language": getattr(
                getattr(self.audio_transcriber, "transcriber", None),
                "last_language",
                None,
            ),
            "timestamped_transcript_segments": len(transcript_segments),
            "ocr_status": ocr_result["status"],
            "ocr_observations": ocr_result["observation_count"],
            "ocr_engine": ocr_result.get("engine"),
            "transcript_text_without_timestamps": transcript_text if not transcript_segments else None,
            "knowledge_storage": knowledge_storage,
            "knowledge_library": self.knowledge_store.stats(),
            "analysis": analysis,
        }

    def register(self, registry: ToolRegistry) -> None:
        """Register the composed local-video workflow as one workspace tool."""
        registry.register(ToolSpec(
            "video.analyze_file",
            lambda arguments: self.analyze_file(
                arguments["path"],
                arguments["output_directory"],
                interval_seconds=arguments.get("interval_seconds", 2),
                max_frames=arguments.get("max_frames", 300),
                user_question=arguments.get("user_question", ""),
                domain=arguments.get("domain", "blender"),
            ),
            PermissionTier.WORKSPACE,
            "Inspect an authorized local Blender, programming, or general tutorial video with timestamped evidence; choose its analysis domain.",
            argument_types={
                "path": str,
                "output_directory": str,
                "interval_seconds": int,
                "max_frames": int,
                "user_question": str,
                "domain": str,
            },
            required_arguments=("path", "output_directory"),
            max_argument_bytes=16_384,
            max_result_bytes=1_048_576,
        ))
        self.source_catalog.register(registry)
        self.knowledge_store.register(registry)
