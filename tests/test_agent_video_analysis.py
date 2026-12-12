import json
from pathlib import Path

import pytest

from aria.agent_kernel import AgentKernel, TaskContext, ToolRegistry
from aria.agent_ollama_video import OllamaLocalVideoProvider
from aria.agent_video_analysis import (
    VideoAnalysisError, VideoAnalyzer, compare_blender_operation_graphs,\n    search_blender_knowledge_records,
)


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
    result = VideoAnalyzer(StaticProvider([_event(audio=[0])])).analyze(_request())
    assert result["analysis_performed"] is True
    assert result["events"][0]["visual_evidence"] == [0]
    assert result["events"][0]["visual_evidence_details"][0]["timestamp_seconds"] == 1.0
    assert result["events"][0]["audio_evidence_details"][0]["text_excerpt"].startswith("The instructor")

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



def test_composed_video_pipeline_uses_timestamped_audio_and_visual_evidence(tmp_path: Path, monkeypatch):
    import wave

    from aria.agent_audio import AudioTranscriber
    from aria.agent_video import VideoIntake, VideoMetadata
    from aria.agent_video_pipeline import BlenderVideoPipeline

    intake = VideoIntake(tmp_path)
    monkeypatch.setattr(
        intake,
        "probe",
        lambda _path: VideoMetadata(
            path="lesson.mp4",
            size_bytes=100,
            duration_seconds=2.0,
            width=640,
            height=480,
            has_audio=True,
            video_codec="h264",
            audio_codec="aac",
        ),
    )

    def fake_extract_frames(_path, output_directory, **_kwargs):
        return {
            "output_directory": output_directory,
            "frame_count": 1,
            "interval_seconds": 2,
            "requested_interval_seconds": 2,
            "frames": [{"path": "frames/frame-0001.jpg", "timestamp_seconds": 0.3}],
        }

    def fake_extract_audio(_path, output_file, **_kwargs):
        target = tmp_path / output_file
        target.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(target), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(16_000)
            audio.writeframes(b"\\x00\\x00" * 16_000)
        return {"audio_file": output_file}

    monkeypatch.setattr(intake, "extract_frames_scene_aware", fake_extract_frames)
    monkeypatch.setattr(intake, "extract_audio", fake_extract_audio)
    audio = AudioTranscriber(
        tmp_path,
        transcriber=lambda _path: [
            {"start_seconds": 0.1, "end_seconds": 0.5, "text": "Add a bevel modifier."}
        ],
    )
    provider = StaticProvider([{
        "start_seconds": 0.2,
        "end_seconds": 0.4,
        "event_type": "modifier",
        "summary": "A modifier is visible in the Blender interface.",
        "visual_evidence": [0],
        "audio_evidence": [0],
        "blender_context": {"operation": "modifier"},
        "confidence": 0.8,
        "uncertainty": "",
    }])
    pipeline = BlenderVideoPipeline(intake, VideoAnalyzer(provider), audio_transcriber=audio)

    result = pipeline.analyze_file("lesson.mp4", "frames")

    assert result["status"] == "completed"
    assert result["transcription_status"] == "completed"
    assert result["timestamped_transcript_segments"] == 1
    assert result["analysis"]["events"][0]["event_type"] == "modifier"



class AnswerProvider(StaticProvider):
    def answer(self, request, events):
        return {
            "text": "The tutorial shows a modifier being added.",
            "event_evidence": [0],
            "confidence": 0.9,
            "uncertainty": "",
        }


def test_video_question_answer_cites_timeline_events():
    analyzer = VideoAnalyzer(AnswerProvider([_event()]))
    request = VideoAnalyzer.build_request(
        duration_seconds=5.0,
        frame_paths=["frames/frame-0001.jpg"],
        frame_timestamps=[1.0],
        user_question="What happens in this part?",
    )

    result = analyzer.analyze(request)

    assert result["answer_status"] == "completed"
    assert result["answer"]["event_evidence"] == [0]
    assert result["answer"]["evidence_details"][0]["start_seconds"] == 1.0


def test_video_question_answer_rejects_unknown_event_citation():
    class InvalidAnswerProvider(StaticProvider):
        def answer(self, request, events):
            return {
                "text": "Unsupported answer.",
                "event_evidence": [9],
                "confidence": 0.9,
                "uncertainty": "",
            }

    request = VideoAnalyzer.build_request(
        duration_seconds=5.0,
        frame_paths=["frames/frame-0001.jpg"],
        frame_timestamps=[1.0],
        user_question="What happens?",
    )
    with pytest.raises(VideoAnalysisError, match="event indexes"):
        VideoAnalyzer(InvalidAnswerProvider([_event()])).analyze(request)



def test_local_ollama_video_answer_uses_event_citations(tmp_path: Path):
    answer = {
        "text": "A modifier is added in this section.",
        "event_evidence": [0],
        "confidence": 0.85,
        "uncertainty": "",
    }
    envelope = {"message": {"content": json.dumps(answer)}}
    opener = FakeOpener(json.dumps(envelope).encode("utf-8"))
    provider = OllamaLocalVideoProvider(tmp_path, "local-vision-model", opener=opener)
    request = VideoAnalyzer.build_request(
        duration_seconds=5.0,
        frame_paths=["frames/frame.jpg"],
        frame_timestamps=[1.0],
        user_question="What does the instructor do?",
    )

    result = provider.answer(request, [{"summary": "A modifier is visible."}])

    assert result["event_evidence"] == [0]
    assert opener.request.full_url.endswith("/api/chat")


def test_local_ollama_video_answer_without_events_reports_uncertainty(tmp_path: Path):
    provider = OllamaLocalVideoProvider(tmp_path, "local-vision-model")
    request = VideoAnalyzer.build_request(
        duration_seconds=5.0,
        frame_paths=["frames/frame.jpg"],
        frame_timestamps=[1.0],
        user_question="What exact shortcut was pressed?",
    )

    result = provider.answer(request, [])

    assert result["event_evidence"] == []
    assert result["confidence"] <= 0.25
    assert result["uncertainty"]


def test_video_request_preserves_scene_change_sampling_labels():
    request = VideoAnalyzer.build_request(
        duration_seconds=8.0,
        frame_paths=["frames/uniform.jpg", "frames/scene.jpg"],
        frame_timestamps=[1.0, 3.0],
        frame_kinds=["uniform", "scene_change"],
    )

    assert request.frames[0].sampling_kind == "uniform"
    assert request.frames[1].sampling_kind == "scene_change"


def test_video_request_rejects_invalid_sampling_labels():
    with pytest.raises(VideoAnalysisError, match="frame_kinds"):
        VideoAnalyzer.build_request(
            duration_seconds=8.0,
            frame_paths=["frames/one.jpg"],
            frame_timestamps=[1.0],
            frame_kinds=["guess"],
        )


def test_video_event_can_cite_timestamped_ocr_observation():
    request = VideoAnalyzer.build_request(
        duration_seconds=5.0,
        frame_paths=["frames/frame.jpg"],
        frame_timestamps=[1.0],
        ocr_observations=[{
            "frame_index": 0,
            "timestamp_seconds": 1.0,
            "text": "Bevel",
            "confidence": 0.92,
            "bbox_normalized": [0.1, 0.2, 0.3, 0.1],
        }],
    )
    event = _event()
    event["visual_evidence"] = []
    event["ocr_evidence"] = [0]

    result = VideoAnalyzer(StaticProvider([event])).analyze(request)

    assert result["events"][0]["ocr_evidence"] == [0]
    assert result["events"][0]["ocr_evidence_details"][0]["text"] == "Bevel"
    assert result["events"][0]["ocr_evidence_details"][0]["timestamp_seconds"] == 1.0


def test_video_request_rejects_ocr_timestamp_not_matching_frame():
    with pytest.raises(VideoAnalysisError, match="timestamp must match"):
        VideoAnalyzer.build_request(
            duration_seconds=5.0,
            frame_paths=["frames/frame.jpg"],
            frame_timestamps=[1.0],
            ocr_observations=[{
                "frame_index": 0,
                "timestamp_seconds": 2.0,
                "text": "Bevel",
                "confidence": 0.92,
                "bbox_normalized": [0.1, 0.2, 0.3, 0.1],
            }],
        )


def test_composed_pipeline_includes_optional_timestamped_ocr(tmp_path: Path, monkeypatch):
    from aria.agent_video import VideoIntake, VideoMetadata
    from aria.agent_video_ocr import TesseractVideoOCR
    from aria.agent_video_pipeline import BlenderVideoPipeline

    intake = VideoIntake(tmp_path)
    monkeypatch.setattr(
        intake,
        "probe",
        lambda _path: VideoMetadata(
            path="lesson.mp4",
            size_bytes=100,
            duration_seconds=3.0,
            width=640,
            height=480,
            has_audio=False,
            video_codec="h264",
            audio_codec=None,
        ),
    )
    monkeypatch.setattr(
        intake,
        "extract_frames_scene_aware",
        lambda *_args, **_kwargs: {
            "output_directory": "frames",
            "frame_count": 1,
            "interval_seconds": 2,
            "requested_interval_seconds": 2,
            "frames": [{
                "path": "frames/frame-0001.jpg",
                "timestamp_seconds": 1.0,
                "kind": "uniform",
            }],
        },
    )
    ocr = TesseractVideoOCR(tmp_path)
    observations = [{
        "frame_index": 0,
        "timestamp_seconds": 1.0,
        "text": "Geometry Nodes",
        "confidence": 0.95,
        "bbox_normalized": [0.1, 0.2, 0.4, 0.08],
    }]
    monkeypatch.setattr(
        ocr,
        "analyze_frames",
        lambda _frames: {
            "status": "completed",
            "engine": "tesseract",
            "observation_count": 1,
            "observations": observations,
        },
    )
    event = _event()
    event["visual_evidence"] = []
    event["ocr_evidence"] = [0]
    pipeline = BlenderVideoPipeline(intake, VideoAnalyzer(StaticProvider([event])), ocr=ocr)

    result = pipeline.analyze_file("lesson.mp4", "frames")

    assert result["ocr_status"] == "completed"
    assert result["ocr_observations"] == 1
    assert result["analysis"]["events"][0]["ocr_evidence_details"][0]["text"] == "Geometry Nodes"


def test_local_ollama_video_provider_maps_ocr_evidence_indexes(tmp_path: Path):
    frame = tmp_path / "frame.jpg"
    frame.write_bytes(b"\xff\xd8fake-jpeg\xff\xd9")
    event = _event()
    event["ocr_evidence"] = [0]
    envelope = {"message": {"content": json.dumps({"events": [event]})}}
    opener = FakeOpener(json.dumps(envelope).encode("utf-8"))
    provider = OllamaLocalVideoProvider(tmp_path, "local-vision-model", opener=opener)
    request = VideoAnalyzer.build_request(
        duration_seconds=5.0,
        frame_paths=["frame.jpg"],
        frame_timestamps=[1.0],
        ocr_observations=[{
            "frame_index": 0,
            "timestamp_seconds": 1.0,
            "text": "Geometry Nodes",
            "confidence": 0.95,
            "bbox_normalized": [0.1, 0.2, 0.4, 0.08],
        }],
    )

    events = provider.analyze(request)
    payload = json.loads(opener.request.data.decode("utf-8"))
    prompt = payload["messages"][0]["content"]

    assert events[0]["ocr_evidence"] == [0]
    assert '"text": "Geometry Nodes"' in prompt
    assert '"frame_local_index": 0' in prompt



def test_blender_operation_graph_preserves_chronology_and_state_evidence():
    first = _event(start=0.8, end=1.2)
    first["summary"] = "The object is selected."
    first["event_type"] = "object_selection"
    first["blender_context"] = {
        "operation": "Select Cube",
        "before_state": "No active object",
        "after_state": "Cube active",
    }
    first["visual_evidence"] = [0]

    second = _event(start=1.8, end=2.2)
    second["summary"] = "The instructor enters Edit Mode."
    second["event_type"] = "ui_navigation"
    second["blender_context"] = {
        "operation": "Enter Edit Mode",
        "before_state": "Cube active",
        "after_state": "Cube in Edit Mode",
    }
    second["visual_evidence"] = [1]

    request = VideoAnalyzer.build_request(
        duration_seconds=5.0,
        frame_paths=["frames/one.jpg", "frames/two.jpg"],
        frame_timestamps=[1.0, 2.0],
    )
    result = VideoAnalyzer(StaticProvider([second, first])).analyze(request)
    graph = result["operation_graph"]

    assert [node["operation"] for node in graph["nodes"]] == [
        "Select Cube", "Enter Edit Mode"
    ]
    assert graph["edges"][0]["relation"] == "next_observed_event"
    assert graph["edges"][0]["state_continuity_match"] is True
    assert graph["edges"][0]["causality_claimed"] is False
    assert graph["nodes"][0]["visual_evidence"] == [0]


def test_blender_operation_graph_does_not_invent_state_continuity():
    first = _event(start=0.8, end=1.2)
    first["blender_context"] = {"operation": "Add Modifier", "after_state": "Bevel visible"}
    first["visual_evidence"] = [0]
    second = _event(start=1.8, end=2.2)
    second["blender_context"] = {"operation": "Change Value", "before_state": "Unknown"}
    second["visual_evidence"] = [1]
    request = VideoAnalyzer.build_request(
        duration_seconds=5.0,
        frame_paths=["frames/one.jpg", "frames/two.jpg"],
        frame_timestamps=[1.0, 2.0],
    )

    graph = VideoAnalyzer(StaticProvider([first, second])).analyze(request)["operation_graph"]

    assert "state_continuity_match" not in graph["edges"][0]



def test_cross_video_comparison_matches_similar_operations_with_separate_evidence():
    first = {
        "nodes": [{
            "event_index": 2,
            "operation": "Add Bevel Modifier",
            "event_type": "modifier",
            "summary": "The instructor adds a bevel modifier.",
            "start_seconds": 12.5,
            "visual_evidence": [4],
            "audio_evidence": [2],
            "ocr_evidence": [1],
        }]
    }
    second = {
        "nodes": [{
            "event_index": 5,
            "operation": "Add Bevel Modifier",
            "event_type": "modifier",
            "summary": "A bevel modifier is added to the object.",
            "start_seconds": 34.0,
            "visual_evidence": [8],
            "audio_evidence": [],
            "ocr_evidence": [3],
        }]
    }

    result = compare_blender_operation_graphs(first, second)

    assert result["status"] == "compared"
    assert result["method"] == "normalized_token_jaccard"
    assert len(result["matches"]) == 1
    assert result["matches"][0]["first_event_index"] == 2
    assert result["matches"][0]["second_event_index"] == 5
    assert result["matches"][0]["first_timestamp_seconds"] == 12.5
    assert result["matches"][0]["second_timestamp_seconds"] == 34.0
    assert result["matches"][0]["first_evidence"]["ocr"] == [1]


def test_cross_video_comparison_reports_unmatched_operations():
    first = {
        "nodes": [{
            "event_index": 0, "operation": "Add Bevel Modifier",
            "event_type": "modifier", "summary": "Bevel modifier added.",
            "start_seconds": 1.0,
        }]
    }
    second = {
        "nodes": [{
            "event_index": 0, "operation": "Move Camera",
            "event_type": "camera", "summary": "Camera moved.",
            "start_seconds": 2.0,
        }]
    }

    result = compare_blender_operation_graphs(first, second)

    assert result["matches"] == []
    assert result["unmatched_first_event_indexes"] == [0]
    assert result["unmatched_second_event_indexes"] == [0]
    assert "not proof" in result["limitations"]


def test_cross_video_comparison_rejects_invalid_threshold_and_nodes():
    with pytest.raises(VideoAnalysisError, match="minimum_similarity"):
        compare_blender_operation_graphs({"nodes": []}, {"nodes": []}, minimum_similarity=1.5)
    with pytest.raises(VideoAnalysisError, match="invalid node"):
        compare_blender_operation_graphs({"nodes": [{"operation": 7}]}, {"nodes": []})



def test_video_analyzer_registers_cross_video_comparison_tool():
    registry = ToolRegistry()
    VideoAnalyzer().register(registry)
    first = {
        "nodes": [{
            "event_index": 0, "operation": "Add Bevel Modifier",
            "event_type": "modifier", "summary": "Bevel added.",
            "start_seconds": 1.0, "visual_evidence": [0],
        }]
    }
    second = {
        "nodes": [{
            "event_index": 0, "operation": "Add Bevel Modifier",
            "event_type": "modifier", "summary": "Bevel added.",
            "start_seconds": 3.0, "visual_evidence": [1],
        }]
    }

    result = AgentKernel(registry).run_step(
        TaskContext(),
        "video.compare_blender_graphs",
        {"first_graph": first, "second_graph": second},
    )

    assert result["status"] == "compared"
    assert len(result["matches"]) == 1



def test_cross_video_comparison_reports_method_and_order_differences():
    first = {
        "nodes": [
            {
                "event_index": 0, "operation": "Add Bevel Modifier",
                "event_type": "modifier", "summary": "Bevel modifier added.",
                "start_seconds": 1.0, "interaction_method": "keyboard shortcut",
                "shortcut": "Ctrl+B", "menu_path": None,
                "parameters": {"segments": 3}, "visual_evidence": [0],
            },
            {
                "event_index": 1, "operation": "Move Camera",
                "event_type": "camera", "summary": "Camera moved.",
                "start_seconds": 2.0, "interaction_method": "toolbar",
                "shortcut": None, "menu_path": None,
                "parameters": {}, "visual_evidence": [1],
            },
        ]
    }
    second = {
        "nodes": [
            {
                "event_index": 4, "operation": "Move Camera",
                "event_type": "camera", "summary": "Camera moved.",
                "start_seconds": 5.0, "interaction_method": "toolbar",
                "shortcut": None, "menu_path": None,
                "parameters": {}, "visual_evidence": [4],
            },
            {
                "event_index": 5, "operation": "Add Bevel Modifier",
                "event_type": "modifier", "summary": "Bevel modifier added.",
                "start_seconds": 6.0, "interaction_method": "menu",
                "shortcut": None, "menu_path": "Add Modifier > Bevel",
                "parameters": {"segments": 5}, "visual_evidence": [5],
            },
        ]
    }

    result = compare_blender_operation_graphs(first, second, minimum_similarity=0.45)

    bevel = next(pair for pair in result["matches"] if pair["first_event_index"] == 0)
    assert bevel["interaction_method_comparison"]["different"] is True
    assert bevel["shortcut_comparison"]["first"] == "Ctrl+B"
    assert bevel["menu_path_comparison"]["second"] == "Add Modifier > Bevel"
    assert bevel["parameter_comparison"]["first"]["segments"] == 3
    assert bevel["parameter_comparison"]["second"]["segments"] == 5
    assert result["order_comparison"]["matched_operations_reordered"] is True
    assert result["order_comparison"]["causality_claimed"] is False



def test_operation_graph_preserves_bounded_geometry_nodes_structure():
    event = _event()
    event["blender_context"] = {
        "operation": "Geometry Nodes edit",
        "node_graph": [{
            "node_type": "GeometryNodeMeshCube",
            "label": "Cube Primitive",
            "inputs": [
                {"socket": "Size", "value": "2.0"},
                {"socket": "Vertices X", "value": "unknown"},
            ],
            "links": [{
                "from_node": "Cube Primitive",
                "from_socket": "Mesh",
                "to_node": "Set Position",
                "to_socket": "Geometry",
            }],
        }],
    }

    result = VideoAnalyzer(StaticProvider([event])).analyze(_request())
    graph = result["operation_graph"]
    node_graph = graph["nodes"][0]["geometry_node_graph"]

    assert node_graph["available"] is True
    assert node_graph["nodes"][0]["node_type"] == "GeometryNodeMeshCube"
    assert node_graph["nodes"][0]["inputs"][0] == {"socket": "Size", "value": "2.0"}
    assert node_graph["links"][0]["from_node"] == "Cube Primitive"
    assert node_graph["links"][0]["to_socket"] == "Geometry"
    assert node_graph["nodes"][0]["inputs"][1]["value"] == "unknown"


def test_operation_graph_bounds_geometry_node_structure():
    from aria.agent_video_analysis import _bounded_geometry_node_graph

    raw = [{
        "node_type": "N" * 200,
        "label": "L" * 200,
        "inputs": [{"socket": "S" * 200, "value": "V" * 300}],
        "links": [{
            "from_node": "A" * 200, "from_socket": "B" * 200,
            "to_node": "C" * 200, "to_socket": "D" * 200,
        }] * 250,
    }] * 150

    result = _bounded_geometry_node_graph(raw)
    assert len(result["nodes"]) == 100
    assert len(result["links"]) == 200
    assert len(result["nodes"][0]["inputs"]) == 1
    assert len(result["nodes"][0]["inputs"][0]["value"]) == 160
    assert len(result["links"][0]["from_node"]) == 120



def test_cross_video_comparison_reports_geometry_node_and_socket_differences():
    def graph(socket_value, link_target):
        return {
            "nodes": [{
                "event_index": 0,
                "operation": "Geometry Nodes edit",
                "event_type": "geometry_nodes",
                "summary": "Geometry Nodes graph is edited.",
                "start_seconds": 1.0,
                "geometry_node_graph": {
                    "available": True,
                    "nodes": [
                        {
                            "node_type": "GeometryNodeMeshCube",
                            "label": "Cube",
                            "inputs": [{"socket": "Size", "value": socket_value}],
                        },
                        {
                            "node_type": "GeometryNodeSetPosition",
                            "label": link_target,
                            "inputs": [],
                        },
                    ],
                    "links": [{
                        "from_node": "Cube", "from_socket": "Mesh",
                        "to_node": link_target, "to_socket": "Geometry",
                    }],
                },
            }]
        }

    result = compare_blender_operation_graphs(
        graph("2.0", "Set Position"),
        graph("3.0", "Transform Geometry"),
        minimum_similarity=0.4,
    )
    comparison = result["matches"][0]["geometry_node_graph_comparison"]

    assert comparison["available"] is True
    assert comparison["shared_node_count"] == 1
    assert comparison["nodes_only_in_first"][0]["label"] == "Set Position"
    assert comparison["nodes_only_in_second"][0]["label"] == "Transform Geometry"
    assert comparison["changed_socket_values"][0]["first_value"] == "2.0"
    assert comparison["changed_socket_values"][0]["second_value"] == "3.0"
    assert comparison["links_only_in_first"]
    assert comparison["links_only_in_second"]



def test_geometry_outcome_requires_visual_evidence_and_is_compared():
    first_event = _event()
    first_event["blender_context"] = {
        "operation": "Geometry Nodes edit",
        "geometry_outcome": {
            "object_or_region": "Cube",
            "before_observation": "Cube is a regular block.",
            "after_observation": "Cube has a rounded edge.",
            "observed_change": "The visible edge appears rounded.",
            "evidence_frame_indexes": [0],
            "confidence": 0.8,
            "uncertainty": "The full mesh is not visible.",
        },
    }
    first = VideoAnalyzer(StaticProvider([first_event])).analyze(_request())
    outcome = first["operation_graph"]["nodes"][0]["geometry_outcome"]
    assert outcome["observed_change"] == "The visible edge appears rounded."
    assert outcome["evidence_frame_indexes"] == [0]

    second_event = _event()
    second_event["blender_context"] = {
        "operation": "Geometry Nodes edit",
        "geometry_outcome": {
            "object_or_region": "Cube",
            "before_observation": "Cube is a regular block.",
            "after_observation": "Cube has a tapered shape.",
            "observed_change": "The visible sides appear tapered.",
            "evidence_frame_indexes": [0],
            "confidence": 0.75,
            "uncertainty": "",
        },
    }
    second = VideoAnalyzer(StaticProvider([second_event])).analyze(_request())
    compared = compare_blender_operation_graphs(
        first["operation_graph"], second["operation_graph"]
    )
    outcome_diff = compared["matches"][0]["geometry_outcome_comparison"]
    assert outcome_diff["observed_change_text_differs"] is True
    assert outcome_diff["causality_claimed"] is False

    invalid_event = _event()
    invalid_event["blender_context"] = {
        "operation": "Geometry Nodes edit",
        "geometry_outcome": {
            "observed_change": "Rounded",
            "evidence_frame_indexes": [99],
        },
    }
    with pytest.raises(VideoAnalysisError, match="visual evidence"):
        VideoAnalyzer(StaticProvider([invalid_event])).analyze(_request())



def test_alternative_geometry_method_candidate_requires_similar_outcome_and_different_graphs():
    def make_graph(operation, event_type, node_type, label, observed_change):
        return {
            "nodes": [{
                "event_index": 0,
                "operation": operation,
                "event_type": event_type,
                "summary": operation,
                "start_seconds": 1.0,
                "geometry_node_graph": {
                    "available": True,
                    "nodes": [{
                        "node_type": node_type,
                        "label": label,
                        "inputs": [{"socket": "Value", "value": "1"}],
                    }],
                    "links": [],
                },
                "geometry_outcome": {
                    "object_or_region": "Cube",
                    "before_observation": "A regular cube.",
                    "after_observation": "A cube with a rounded edge.",
                    "observed_change": observed_change,
                    "evidence_frame_indexes": [0],
                    "confidence": 0.8,
                    "uncertainty": "",
                },
            }]
        }

    first = make_graph(
        "Bevel modifier setup", "modifier", "GeometryNodeSetPosition",
        "Set Position", "Cube edge appears rounded.",
    )
    second = make_graph(
        "Procedural edge treatment", "geometry_nodes", "GeometryNodeMeshCube",
        "Cube Primitive", "Rounded cube edge is visible.",
    )
    result = compare_blender_operation_graphs(
        first, second, minimum_similarity=0.35
    )

    assert result["matches"] == []
    assert len(result["alternative_method_candidates"]) == 1
    candidate = result["alternative_method_candidates"][0]
    assert candidate["semantic_equivalence_confirmed"] is False
    assert candidate["geometry_graph_difference"]["available"] is True
    assert candidate["geometry_graph_difference"]["first_node_count"] == 1



def test_blender_analysis_emits_evidence_linked_procedure_draft():
    event = _event()
    event["blender_context"] = {
        "operation": "Add bevel modifier",
        "interaction_method": "F3 search",
        "shortcut": "F3",
        "menu_path": "Object > Add Modifier > Bevel",
        "parameters": {"Amount": "0.2", "Segments": "3"},
        "before_state": "Cube has sharp edges.",
        "after_state": "Cube has softened edges.",
        "geometry_outcome": {
            "object_or_region": "Cube",
            "before_observation": "Sharp edges.",
            "after_observation": "Edges look softened.",
            "observed_change": "Visible edges are softened.",
            "evidence_frame_indexes": [0],
            "confidence": 0.85,
            "uncertainty": "Exact modifier settings may be partially obscured.",
        },
    }
    result = VideoAnalyzer(StaticProvider([event])).analyze(_request())
    recipe = result["procedure_recipe"]

    assert recipe["status"] == "draft"
    assert recipe["execution_ready"] is False
    assert recipe["step_count"] == 1
    step = recipe["steps"][0]
    assert step["action_observed"] == "Add bevel modifier"
    assert step["shortcut"] == "F3"
    assert step["parameters_observed"]["Segments"] == "3"
    assert step["visual_evidence"] == [0]
    assert "incomplete" in recipe["limitations"]


def test_procedure_recipe_marks_steps_with_missing_evidence_for_review():
    event = _event()
    event["blender_context"] = {
        "operation": "Adjust modifier",
        "parameters": {},
        "before_state": "Cube selected",
    }
    event["visual_evidence"] = [0]
    event["audio_evidence"] = []
    event["ocr_evidence"] = []
    result = VideoAnalyzer(StaticProvider([event])).analyze(_request())
    recipe = result["procedure_recipe"]
    step = recipe["steps"][0]

    assert step["evidence_counts"] == {"visual": 1, "audio": 0, "ocr": 0}
    assert step["review_required"] is True
    assert "no_audio_evidence" in step["review_flags"]
    assert "no_parameters_observed" in step["review_flags"]
    assert "state_transition_incomplete" in step["review_flags"]
    assert recipe["review_required_step_count"] == 1
    assert recipe["execution_ready"] is False


def test_analysis_emits_searchable_evidence_linked_blender_knowledge_records():
    event = _event()
    event["blender_context"] = {
        "operation": "Add Bevel Modifier",
        "parameters": {"Segments": "3", "Amount": "0.2"},
        "node_graph": [{
            "node_type": "GeometryNodeSetPosition",
            "label": "Set Position",
            "inputs": [{"socket": "Offset", "value": "1, 0, 0"}],
            "links": [],
        }],
        "geometry_outcome": {
            "object_or_region": "Cube",
            "observed_change": "The visible edges appear rounded.",
            "evidence_frame_indexes": [0],
            "confidence": 0.8,
            "uncertainty": "Only one viewport angle is visible.",
        },
    }
    result = VideoAnalyzer(StaticProvider([event])).analyze(_request())
    records = result["blender_knowledge_records"]

    assert len(records) == 1
    assert records[0]["title"] == "Add Bevel Modifier"
    assert "GeometryNodeSetPosition" in records[0]["search_text"]
    assert records[0]["visual_evidence"] == [0]
    assert records[0]["training_approved"] is False
    matches = search_blender_knowledge_records(records, "Bevel Segments")
    assert len(matches) == 1
    assert matches[0]["match_score"] > 0


def test_blender_knowledge_search_validates_query_and_limit():
    with pytest.raises(VideoAnalysisError, match="query"):
        search_blender_knowledge_records([], " ")
    with pytest.raises(VideoAnalysisError, match="limit"):
        search_blender_knowledge_records([], "bevel", limit=0)
