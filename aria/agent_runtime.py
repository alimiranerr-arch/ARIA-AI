"""Explicit local Agent Mode composition root.

This factory wires already-installed local services into AgentRunner. It does
not download models, capture microphone input, or grant external permissions.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

from aria.agent_audio import AudioTranscriber
from aria.agent_control import AgentControl
from aria.agent_kernel import AgentKernel
from aria.agent_local_ollama import OllamaLocalEvidenceReviewer, OllamaLocalPlannerProvider
from aria.agent_planner_interface import PlannerProvider
from aria.agent_runner import AgentRunner
from aria.agent_research import ResearchKnowledgeStore
from aria.agent_research_provider import BraveWebSearchProvider
from aria.agent_video import VideoIntake
from aria.agent_video_ocr import TesseractVideoOCR
from aria.agent_video_pipeline import BlenderVideoPipeline
from aria.agent_whisper_local import FasterWhisperLocalTranscriber
from training.audio_knowledge_ingest import AudioKnowledgeIngestor
from training.video_knowledge_store import VideoKnowledgeStore


@dataclass(frozen=True)
class LocalAgentRuntime:
    """Composed runtime and optional local media services."""

    runner: AgentRunner
    video_pipeline: BlenderVideoPipeline | None
    audio_transcriber: AudioTranscriber | None
    audio_learning_ingestor: AudioKnowledgeIngestor | None
    ocr: TesseractVideoOCR | None
    research_store: ResearchKnowledgeStore
    research_search_enabled: bool
    research_review_enabled: bool


def create_local_agent_runtime(
    workspace: str | Path,
    planner: PlannerProvider,
    *,
    vision_model: str | None = None,
    research_review_model: str | None = None,
    speech_model_directory: str | Path | None = None,
    speech_device: str = "cpu",
    speech_compute_type: str = "int8",
    speech_beam_size: int = 5,
    enable_ocr: bool = False,
    ocr_executable: str = "tesseract",
    ocr_languages: str = "eng+tur",
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
    control: AgentControl | None = None,
) -> LocalAgentRuntime:
    """Build Agent Mode with explicitly configured, preinstalled local services.

    A vision pipeline is enabled only when a local Ollama model name is given.
    Speech is enabled only when an existing local Faster-Whisper model directory
    is given. Optional OCR requires a separately installed Tesseract executable.
    """
    root = Path(workspace).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError("Agent workspace must be an existing directory")
    if research_review_model is not None and (
        not isinstance(research_review_model, str) or not research_review_model.strip()
    ):
        raise ValueError("research_review_model must be a non-empty local Ollama model name")
    if vision_model is not None and (
        not isinstance(vision_model, str) or not vision_model.strip()
    ):
        raise ValueError("vision_model must be a non-empty local Ollama model name")
    if type(enable_ocr) is not bool:
        raise TypeError("enable_ocr must be a bool")

    audio_transcriber = None
    if speech_model_directory is not None:
        local_asr = FasterWhisperLocalTranscriber(
            str(speech_model_directory),
            device=speech_device,
            compute_type=speech_compute_type,
            beam_size=speech_beam_size,
        )
        audio_transcriber = AudioTranscriber(root, transcriber=local_asr)

    ocr = (
        TesseractVideoOCR(
            root,
            executable=ocr_executable,
            languages=ocr_languages,
        )
        if enable_ocr
        else None
    )

    video_pipeline = None
    if vision_model is not None:
        intake = VideoIntake(root, ffmpeg=ffmpeg, ffprobe=ffprobe)
        video_pipeline = BlenderVideoPipeline.with_local_ollama(
            intake,
            vision_model.strip(),
            audio_transcriber=audio_transcriber,
            ocr=ocr,
        )

    kernel = AgentKernel()
    audio_learning_ingestor = None
    if audio_transcriber is not None:
        media_knowledge_store = (
            video_pipeline.knowledge_store if video_pipeline is not None
            else VideoKnowledgeStore(root)
        )
        audio_learning_ingestor = AudioKnowledgeIngestor(
            audio_transcriber, media_knowledge_store
        )
        audio_learning_ingestor.register(kernel.tools)
    research_store = ResearchKnowledgeStore(root)
    research_store.register_tools(kernel.tools)
    research_review_enabled = research_review_model is not None
    if research_review_enabled:
        reviewer = OllamaLocalEvidenceReviewer(research_review_model.strip())
        research_store.register_claim_review_tool(kernel.tools, reviewer)
    research_api_key = os.environ.get("BRAVE_SEARCH_API_KEY", "").strip()
    research_search_enabled = bool(research_api_key)
    if research_search_enabled:
        provider = BraveWebSearchProvider(research_api_key)
        research_store.register_search_tool(kernel.tools, provider)
        research_store.register_multi_search_tool(kernel.tools, provider)
    runner = AgentRunner(
        kernel,
        planner,
        control=control,
        video_pipeline=video_pipeline,
        speech_transcriber=audio_transcriber,
    )
    return LocalAgentRuntime(
        runner=runner,
        video_pipeline=video_pipeline,
        audio_transcriber=audio_transcriber,
        audio_learning_ingestor=audio_learning_ingestor,
        ocr=ocr,
        research_store=research_store,
        research_search_enabled=research_search_enabled,
        research_review_enabled=research_review_enabled,
    )



def create_local_ollama_agent_runtime(
    workspace: str | Path,
    planner_model: str,
    *,
    planner_endpoint: str = "http://127.0.0.1:11434",
    planner_timeout_seconds: float = 30,
    vision_model: str | None = None,
    research_review_model: str | None = None,
    speech_model_directory: str | Path | None = None,
    speech_device: str = "cpu",
    speech_compute_type: str = "int8",
    speech_beam_size: int = 5,
    enable_ocr: bool = False,
    ocr_executable: str = "tesseract",
    ocr_languages: str = "eng+tur",
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
    control: AgentControl | None = None,
) -> LocalAgentRuntime:
    """Compose Agent Mode with an already-running local Ollama planner.

    The planner model must already be installed and Ollama must already be
    running on loopback. This helper does not download or launch anything.
    """
    planner = OllamaLocalPlannerProvider(
        planner_model,
        endpoint=planner_endpoint,
        timeout_seconds=planner_timeout_seconds,
    )
    return create_local_agent_runtime(
        workspace,
        planner,
        vision_model=vision_model,
        research_review_model=research_review_model,
        speech_model_directory=speech_model_directory,
        speech_device=speech_device,
        speech_compute_type=speech_compute_type,
        speech_beam_size=speech_beam_size,
        enable_ocr=enable_ocr,
        ocr_executable=ocr_executable,
        ocr_languages=ocr_languages,
        ffmpeg=ffmpeg,
        ffprobe=ffprobe,
        control=control,
    )
