import hashlib

import pytest

from training.video_learning_pipeline import (
    VideoPipelineError,
    analyze_video_assets,
)


HASH = hashlib.sha256(b"source").hexdigest()


def media_assets(tmp_path, *, sampling_mode="uniform"):
    frame = tmp_path / "frame_0001.jpg"
    frame.write_bytes(b"frame")
    result = {
        "source_sha256": HASH,
        "frames": [str(frame)],
        "sampling_mode": sampling_mode,
        "frame_interval_seconds": 10,
    }
    if sampling_mode == "scene":
        result["frame_timestamps_seconds"] = [4.25]
    return result


def transcript():
    return {
        "segments": [{"start_ms": 4000, "end_ms": 5000, "text": "Create a variable."}],
        "approved_for_training": False,
        "review_status": "pending",
    }


def test_pipeline_connects_frames_transcript_and_analyzer(tmp_path):
    assets = media_assets(tmp_path)

    class FakeAnalyzer:
        def analyze(self, evidence):
            assert evidence[0]["kind"] == "frame_reference"
            assert evidence[0]["reference"] == assets["frames"][0]
            assert evidence[1]["kind"] == "transcript"
            assert evidence[1]["transcript_text"] == "Create a variable."
            return {
                "title": "Variables",
                "summary": "A short lesson draft.",
                "claims": [{
                    "statement": "The speaker introduces a variable.",
                    "evidence_ids": ["e000001"],
                }],
            }

    result = analyze_video_assets(
        assets, source_sha256=HASH, transcription=transcript(),
        analyzer=FakeAnalyzer()
    )

    assert result["pipeline_status"] == "draft_pending_review"
    assert result["review_status"] == "pending"
    assert result["training_approval"] == "not_approved"
    assert result["analysis"]["lesson"]["claims"][0]["evidence_ids"] == ["e000001"]
    assert result["timeline"]["interpretation_status"] == "not_performed"


def test_pipeline_without_model_reports_not_configured(tmp_path):
    result = analyze_video_assets(
        media_assets(tmp_path), source_sha256=HASH, transcription=transcript()
    )
    assert result["pipeline_status"] == "not_configured"
    assert result["analysis"]["lesson"] is None
    assert result["training_approval"] == "not_approved"


def test_pipeline_rejects_wrong_source_hash(tmp_path):
    with pytest.raises(VideoPipelineError, match="source hash"):
        analyze_video_assets(
            media_assets(tmp_path), source_sha256="wrong-hash",
            transcription=transcript()
        )


def test_scene_mode_requires_timestamp_for_every_frame(tmp_path):
    assets = media_assets(tmp_path, sampling_mode="scene")
    assets["frame_timestamps_seconds"] = []
    with pytest.raises(VideoPipelineError, match="one timestamp"):
        analyze_video_assets(assets, source_sha256=HASH)


def test_pipeline_rejects_transcript_already_approved_for_training(tmp_path):
    item = transcript()
    item["approved_for_training"] = True
    with pytest.raises(VideoPipelineError, match="unapproved"):
        analyze_video_assets(
            media_assets(tmp_path), source_sha256=HASH, transcription=item
        )


def test_pipeline_rejects_non_object_transcription(tmp_path):
    with pytest.raises(VideoPipelineError, match="transcription must be an object"):
        analyze_video_assets(
            media_assets(tmp_path), source_sha256=HASH, transcription=[]
        )
