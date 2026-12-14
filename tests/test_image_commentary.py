import pytest

from aria.image_commentary import (
    ImageCommentarySettings,
    image_commentary_guidance,
)


def test_commentary_is_disabled_by_default():
    settings = ImageCommentarySettings()
    assert settings.enabled is False
    assert "disabled" in image_commentary_guidance(settings).lower()


def test_candid_mode_allows_direct_constructive_image_feedback():
    settings = ImageCommentarySettings(enabled=True, style="candid")
    guidance = image_commentary_guidance(settings)
    assert "frank and specific" in guidance
    assert "actionable, constructive improvements" in guidance
    assert "Never shame" in guidance


def test_topics_can_be_individually_disabled():
    settings = ImageCommentarySettings(
        enabled=True,
        describe_scene=False,
        discuss_composition=False,
        discuss_art_and_design=False,
        read_visible_text=False,
        offer_constructive_feedback=False,
    )
    guidance = image_commentary_guidance(settings)
    assert "answer only the user's specific image question" in guidance
    assert "describe visible objects" not in guidance


def test_invalid_settings_are_rejected():
    with pytest.raises(ValueError, match="style"):
        ImageCommentarySettings(style="unfiltered")
    with pytest.raises(ValueError, match="enabled"):
        ImageCommentarySettings(enabled=1)
