from dataclasses import replace

import pytest

from aria.learning_records import create_learning_record
from training.video_audio_alignment import align_audio_visual_records


def _record(source_type, start, end, content, source_id="course-01"):
    pending = create_learning_record(
        source_type=source_type,
        source_id=source_id,
        title="Authorized tutorial",
        content=content,
        source_url="https://example.org/tutorial",
        license_name="Permission confirmed",
        language="en",
        start_ms=start,
        end_ms=end,
        processing_provenance=["human-reviewed-description"],
    )
    return replace(pending, decision="approved", upstream_sources_reviewed=True)


def test_aligns_visual_descriptions_to_overlapping_audio_segments():
    audio = [
        _record("audio", 1000, 3000, "The instructor explains variables."),
        _record("audio", 4000, 5000, "Now open the editor."),
    ]
    visuals = [
        _record("video", 1500, 2500, "On-screen code editor shows a variable."),
        _record("video", 9000, 9500, "A later unrelated slide."),
    ]

    result = align_audio_visual_records(audio, visuals, tolerance_ms=0)

    assert result[0].alignment_status == "aligned"
    assert result[0].visual_descriptions == (
        "On-screen code editor shows a variable.",
    )
    assert result[1].alignment_status == "audio_only_no_visual_match"
    assert result[1].visual_descriptions == ()


def test_tolerance_is_bounded_and_used_for_nearby_frame():
    audio = [_record("audio", 5000, 5500, "Explanation.")]
    visuals = [_record("video", 5700, 6000, "Frame description.")]
    assert align_audio_visual_records(audio, visuals, tolerance_ms=200)[0].alignment_status == "aligned"
    with pytest.raises(ValueError, match="tolerance"):
        align_audio_visual_records(audio, visuals, tolerance_ms=5001)


def test_rejects_pending_or_unreviewed_sources():
    audio = [create_learning_record(
        source_type="audio", source_id="course-01", title="T", content="Transcript",
        license_name="Review pending", language="en", start_ms=0, end_ms=100,
    )]
    with pytest.raises(ValueError, match="reviewed provenance"):
        align_audio_visual_records(audio, [])


def test_rejects_mixed_source_ids_and_wrong_record_types():
    audio = [_record("audio", 0, 100, "Transcript")]
    foreign_visual = [_record("video", 0, 100, "Frame", source_id="other-course")]
    with pytest.raises(ValueError, match="source_id"):
        align_audio_visual_records(audio, foreign_visual)
    with pytest.raises(ValueError, match="expected video"):
        align_audio_visual_records(audio, [_record("audio", 0, 100, "Not a visual")])


def test_rejects_missing_audio_and_unbounded_input_shapes():
    visual = [_record("video", 0, 100, "Frame")]
    with pytest.raises(ValueError, match="at least one audio"):
        align_audio_visual_records([], visual)
    with pytest.raises(ValueError, match="must be lists"):
        align_audio_visual_records((), visual)
