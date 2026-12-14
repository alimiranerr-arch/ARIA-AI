"""User-controlled, respectful commentary preferences for image analysis.

This module defines response policy only; it does not perform vision inference.
The current vision encoder is experimental and untrained.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

CommentaryStyle = Literal["balanced", "candid", "gentle"]


@dataclass(frozen=True)
class ImageCommentarySettings:
    """Preferences for optional comments about user-provided images.

    Commentary is opt-in by default. Even in candid mode, feedback must remain
    respectful and must not rate or shame a person's body or physical traits.
    """

    enabled: bool = False
    style: CommentaryStyle = "balanced"
    describe_scene: bool = True
    discuss_composition: bool = True
    discuss_art_and_design: bool = True
    read_visible_text: bool = True
    offer_constructive_feedback: bool = True

    def __post_init__(self) -> None:
        if type(self.enabled) is not bool:
            raise ValueError("enabled must be a Boolean")
        if self.style not in {"balanced", "candid", "gentle"}:
            raise ValueError("style must be balanced, candid, or gentle")
        for name in (
            "describe_scene",
            "discuss_composition",
            "discuss_art_and_design",
            "read_visible_text",
            "offer_constructive_feedback",
        ):
            if type(getattr(self, name)) is not bool:
                raise ValueError(f"{name} must be a Boolean")


def image_commentary_guidance(settings: ImageCommentarySettings) -> str:
    """Return a concise policy prompt for a downstream, capable vision model."""
    if not isinstance(settings, ImageCommentarySettings):
        raise TypeError("settings must be ImageCommentarySettings")
    if not settings.enabled:
        return "Image commentary is disabled. Do not volunteer image opinions."

    styles = {
        "balanced": "Use clear, balanced, matter-of-fact language.",
        "candid": "Be frank and specific; do not flatter or conceal useful criticism.",
        "gentle": "Use a gentle, encouraging tone while staying truthful.",
    }
    topics = []
    if settings.describe_scene:
        topics.append("describe visible objects, actions, and scene context")
    if settings.discuss_composition:
        topics.append("comment on framing, layout, lighting, and composition")
    if settings.discuss_art_and_design:
        topics.append("give specific feedback on artwork, graphics, and design")
    if settings.read_visible_text:
        topics.append("transcribe or explain visible text when requested")
    if settings.offer_constructive_feedback:
        topics.append("offer actionable, constructive improvements")

    topic_text = "; ".join(topics) if topics else "answer only the user's specific image question"
    return (
        "Image commentary is enabled. "
        + styles[settings.style]
        + " You may give honest opinions about the image's content and creative "
        "or technical qualities. Focus on observable evidence, distinguish "
        "uncertainty from fact, and do not invent details. "
        + "Allowed focus: "
        + topic_text
        + ". Never shame, rate, compare, or criticize a person's body or "
        "physical traits; do not reinforce harmful appearance ideals. "
        + "Do not provide sexualized commentary about minors or graphic "
        "descriptions of violence or self-harm. Respect privacy and avoid "
        "guessing sensitive personal traits."
    )
