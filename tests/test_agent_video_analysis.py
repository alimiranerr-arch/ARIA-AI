import json
from pathlib import Path

import pytest

from aria.agent_kernel import AgentKernel, TaskContext, ToolRegistry
from aria.agent_ollama_video import OllamaLocalVideoProvider
from aria.agent_video_analysis import VideoAnalysisError, VideoAnalyzer


class StaticProvider:
    def __init__(self, events):
        self.events = events

    def analyze(self, request):
        return self.events


def _event(*, start=1.0, end=1.5, visual=None, audio=None):
    return {
        "start_seconds": start,
        "end_seconds": end,
        "event_type": "modeling_operation",
        "summary": "The visible mesh changes in the viewport.",
        "visual_evidence": [0] if visual is None else visual,
        "audio_evidence": [] if audio is None else audio,
        "blender_context": {"operation": "unknown"},
        "confidence": 0.7,
        "uncertainty": "The exact operation is not legible.",
    }


def _request():
    return VideoAnalyzer.build_request(
        duration_seconds=5.0,
        frame_paths=["frames/frame-0001.jpg"],
        frame_timestamps=[1.0],
        transcript=[{
            "start_seconds": 1.0,
            "end_seconds": 1.4,
            "text": "The instructor changes the mesh.",
        }],
    )


def test_no_provider_does_not_claim_semantic_analysis():
    result = VideoAnalyzer().analyze(_request())
    assert result["status"] == "provider_not_configured"
    assert result["analysis_performed"] is False
    assert result["events"] == []


def test_video_analysis_requires_evidence_and_temporal_alignment():
    result = VideoAnalyzer(StaticProvider([_event()])).analyze(_request())
    assert result["analysis_performed"] is True
    assert result["events"][0]["visual_evidence"] == [0]

    with pytest.raises(VideoAnalysisError, match="temporally aligned"):
        VideoAnalyzer(StaticProvider([_event(start=3.0, end=3.5)])).analyze(_request())


def test_video_request_rejects_traversal_and_bad_timestamps():
    with pytest.raises(VideoAnalysisError):
        VideoAnalyzer.build_request(
            duration_seconds=5.0,
            frame_paths=["../outside.jpg"],
            frame_timestamps=[1.0],
        )
    with pytest.raises(VideoAnalysisError):
        VideoAnalyzer.build_request(
            duration_seconds=5.0,
            frame_paths=["frames/frame.jpg"],
            frame_timestamps=[6.0],
        )


def test_video_analyzer_registers_agent_tool():
    registry = ToolRegistry()
    analyzer = VideoAnalyzer(StaticProvider([_event()]))
    analyzer.register(registry)
    result = AgentKernel(registry).run_step(
        TaskContext(),
        "video.analyze_blender",
        {
            "duration_seconds": 5.0,
            "frame_paths": ["frames/frame-0001.jpg"],
            "frame_timestamps": [1.0],
        },
    )
    assert result["status"] == "completed"
    assert result["events"][0]["event_type"] == "modeling_operation"


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit):
        return self.payload


class FakeOpener:
    def __init__(self, payload):
        self.payload = payload
        self.request = None

    def open(self, request, timeout):
        self.request = request
        assert timeout > 0
        return FakeResponse(self.payload)


def test_local_ollama_provider_sends_local_jpeg_and_maps_evidence(tmp_path: Path):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"\xff\xd8fake-jpeg\xff\xd9")
    model_output = {"events": [_event()]}
    envelope = {"message": {"content": json.dumps(model_output)}}
    opener = FakeOpener(json.dumps(envelope).encode("utf-8"))
    provider = OllamaLocalVideoProvider(tmp_path, "local-vision-model", opener=opener)

    events = provider.analyze(VideoAnalyzer.build_request(
        duration_seconds=5.0,
        frame_paths=["frame.jpg"],
        frame_timestamps=[1.0],
    ))

    assert opener.request.full_url == "http://127.0.0.1:11434/api/chat"
    assert events[0]["visual_evidence"] == [0]
    assert events[0]["audio_evidence"] == []


def test_local_ollama_provider_rejects_remote_endpoint(tmp_path: Path):
    with pytest.raises(ValueError, match="loopback"):
        OllamaLocalVideoProvider(
            tmp_path, "local-vision-model", endpoint="https://example.com"
        )
