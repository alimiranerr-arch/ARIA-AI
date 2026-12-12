"""Evidence-grounded, provider-neutral video analysis contracts.

This module does not contain a vision or speech model. It coordinates a trusted,
explicitly injected analyzer and validates its timestamped observations. Blender
is the first domain profile; observations must cite frame and/or transcript evidence.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any, Callable, Mapping, Sequence

from aria.agent_kernel import PermissionTier, ToolRegistry, ToolSpec


MAX_FRAMES = 600
MAX_TRANSCRIPT_SEGMENTS = 2_000
MAX_EVENTS = 300
MAX_TEXT_CHARS = 2_000
BLENDER_EVENT_TYPES = {
    "scene_overview", "object_selection", "modeling_operation", "modifier",
    "geometry_nodes", "material", "lighting", "camera", "animation",
    "rigging", "simulation", "render", "ui_navigation", "other",
}
PROGRAMMING_EVENT_TYPES = {
    "concept_explanation", "code_written", "syntax", "api_usage",
    "command_execution", "error_observed", "debugging_step",
    "test_execution", "output_observed", "project_structure", "tooling", "other",
}


class VideoAnalysisError(ValueError):
    """Raised when a video analysis request or provider response is invalid."""


@dataclass(frozen=True)
class FrameReference:
    path: str
    timestamp_seconds: float
    sampling_kind: str = "uniform"


@dataclass(frozen=True)
class TranscriptSegment:
    start_seconds: float
    end_seconds: float
    text: str


@dataclass(frozen=True)
class VideoAnalysisRequest:
    duration_seconds: float
    frames: tuple[FrameReference, ...]
    transcript: tuple[TranscriptSegment, ...]
    domain: str = "blender"
    user_question: str = ""
    ocr_observations: tuple[Mapping[str, Any], ...] = ()


@dataclass(frozen=True)
class VideoEvent:
    start_seconds: float
    end_seconds: float
    event_type: str
    summary: str
    visual_evidence: tuple[int, ...]
    audio_evidence: tuple[int, ...]
    blender_context: Mapping[str, Any]
    confidence: float
    uncertainty: str
    ocr_evidence: tuple[int, ...] = ()


def _bounded_geometry_node_graph(
    value: Any, *, max_nodes: int = 100, max_links: int = 200, max_inputs: int = 500
) -> dict[str, Any]:
    """Keep only bounded, explicitly observed Geometry Nodes structure."""
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes)):
        return {"nodes": [], "links": [], "available": False}
    nodes: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []
    input_count = 0
    for raw_node in list(value)[:max(0, max_nodes)]:
        if not isinstance(raw_node, Mapping):
            continue
        node_type = raw_node.get("node_type")
        label = raw_node.get("label")
        if not isinstance(node_type, str) or not isinstance(label, str):
            continue
        inputs: list[dict[str, str]] = []
        raw_inputs = raw_node.get("inputs", [])
        if isinstance(raw_inputs, Sequence) and not isinstance(raw_inputs, (str, bytes)):
            for raw_input in list(raw_inputs)[:min(50, max(0, max_inputs - input_count))]:
                if isinstance(raw_input, Mapping):
                    socket, socket_value = raw_input.get("socket"), raw_input.get("value")
                    if isinstance(socket, str) and isinstance(socket_value, str):
                        inputs.append({"socket": socket[:100], "value": socket_value[:160]})
                        input_count += 1
        node_links = raw_node.get("links", [])
        if isinstance(node_links, Sequence) and not isinstance(node_links, (str, bytes)):
            for raw_link in list(node_links)[:max(0, max_links - len(links))]:
                if isinstance(raw_link, Mapping):
                    source, target = raw_link.get("from_socket"), raw_link.get("to_socket")
                    source_node, target_node = raw_link.get("from_node"), raw_link.get("to_node")
                    if isinstance(source, str) and isinstance(target, str):
                        links.append({
                            "node_label": label[:120],
                            "from_node": source_node[:120] if isinstance(source_node, str) else None,
                            "from_socket": source[:100],
                            "to_node": target_node[:120] if isinstance(target_node, str) else None,
                            "to_socket": target[:100],
                        })
        nodes.append({
            "node_type": node_type[:120],
            "label": label[:120],
            "inputs": inputs,
        })
    return {
        "nodes": nodes,
        "links": links[:max(0, max_links)],
        "available": bool(nodes or links),
    }


def _build_operation_graph(events: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Build a cautious chronological graph; edges do not imply causation."""
    ordered_events = sorted(
        enumerate(events),
        key=lambda pair: (pair[1]["start_seconds"], pair[1]["end_seconds"], pair[0]),
    )
    nodes: list[dict[str, Any]] = []
    remaining_geometry_nodes = 500
    remaining_geometry_links = 1_000
    remaining_geometry_inputs = 2_500
    for index, (_source_index, event) in enumerate(ordered_events):
        context = event.get("blender_context", {})
        if not isinstance(context, Mapping):
            context = {}
        operation = context.get("operation")
        if not isinstance(operation, str) or not operation.strip():
            operation = event.get("event_type", "unknown")
        before_state = context.get("before_state")
        after_state = context.get("after_state")
        interaction_method = context.get("interaction_method")
        shortcut = context.get("shortcut")
        menu_path = context.get("menu_path")
        parameters = context.get("parameters")
        selected_object = context.get("selected_object")
        active_tool = context.get("active_tool")
        selected_object_evidence = context.get("selected_object_evidence_frame_indexes", [])
        active_tool_evidence = context.get("active_tool_evidence_frame_indexes", [])
        operation_evidence = context.get("operation_evidence_frame_indexes", [])
        state_change_evidence = context.get("state_change_evidence_frame_indexes", [])
        geometry_outcome = context.get("geometry_outcome", {})
        if not isinstance(geometry_outcome, Mapping):
            geometry_outcome = {}
        geometry_node_graph = _bounded_geometry_node_graph(
            context.get("node_graph", []),
            max_nodes=min(100, remaining_geometry_nodes),
            max_links=min(200, remaining_geometry_links),
            max_inputs=min(500, remaining_geometry_inputs),
        )
        remaining_geometry_nodes -= len(geometry_node_graph["nodes"])
        remaining_geometry_links -= len(geometry_node_graph["links"])
        remaining_geometry_inputs -= sum(
            len(item["inputs"]) for item in geometry_node_graph["nodes"]
        )
        nodes.append({
            "event_id": f"event-{index}",
            "event_index": index,
            "start_seconds": event["start_seconds"],
            "end_seconds": event["end_seconds"],
            "operation": operation[:160],
            "selected_object": selected_object[:160] if isinstance(selected_object, str) and selected_object.strip().casefold() not in {"", "unknown", "n/a"} else None,
            "selected_object_evidence_frame_indexes": list(selected_object_evidence[:20]) if isinstance(selected_object_evidence, list) else [],
            "active_tool": active_tool[:160] if isinstance(active_tool, str) and active_tool.strip().casefold() not in {"", "unknown", "n/a"} else None,
            "active_tool_evidence_frame_indexes": list(active_tool_evidence[:20]) if isinstance(active_tool_evidence, list) else [],
            "operation_evidence_frame_indexes": list(operation_evidence[:20]) if isinstance(operation_evidence, list) else [],
            "state_change_evidence_frame_indexes": list(state_change_evidence[:20]) if isinstance(state_change_evidence, list) else [],
            "event_type": event["event_type"],
            "summary": event["summary"],
            "before_state": before_state[:500] if isinstance(before_state, str) else None,
            "after_state": after_state[:500] if isinstance(after_state, str) else None,
            "interaction_method": interaction_method[:160] if isinstance(interaction_method, str) and interaction_method.strip().casefold() not in {"", "unknown", "n/a"} else None,
            "shortcut": shortcut[:80] if isinstance(shortcut, str) and shortcut.strip().casefold() not in {"", "unknown", "n/a"} else None,
            "menu_path": menu_path[:240] if isinstance(menu_path, str) and menu_path.strip().casefold() not in {"", "unknown", "n/a"} else None,
            "parameters": {
                str(key)[:80]: value[:160] if isinstance(value, str) else value
                for key, value in list(parameters.items())[:30]
                if isinstance(key, str) and (
                    isinstance(value, (str, int, float, bool)) or value is None
                )
            } if isinstance(parameters, Mapping) else {},
            "geometry_node_graph": geometry_node_graph,
            "ui_region_evidence": [
                dict(region) for region in context.get("ui_region_evidence", [])
                if isinstance(region, Mapping)
            ][:30],
            "geometry_outcome": {
                "object_or_region": geometry_outcome.get("object_or_region", "unknown"),
                "before_observation": geometry_outcome.get("before_observation", "unknown"),
                "after_observation": geometry_outcome.get("after_observation", "unknown"),
                "observed_change": geometry_outcome.get("observed_change", "unknown"),
                "evidence_frame_indexes": list(geometry_outcome.get("evidence_frame_indexes", [])),
                "confidence": geometry_outcome.get("confidence", 0.0),
                "uncertainty": geometry_outcome.get("uncertainty", "No supported viewport outcome was identified."),
            },
            "visual_evidence": list(event.get("visual_evidence", [])),
            "audio_evidence": list(event.get("audio_evidence", [])),
            "ocr_evidence": list(event.get("ocr_evidence", [])),
            "confidence": event["confidence"],
        })

    edges: list[dict[str, Any]] = []
    for previous, current in zip(nodes, nodes[1:]):
        edge = {
            "from": previous["event_id"],
            "to": current["event_id"],
            "relation": "next_observed_event",
            "temporal_gap_seconds": max(
                0.0, current["start_seconds"] - previous["end_seconds"]
            ),
            "causality_claimed": False,
        }
        previous_after = previous["after_state"]
        current_before = current["before_state"]
        if previous_after and current_before:
            edge["state_continuity_match"] = previous_after.casefold() == current_before.casefold()
        edges.append(edge)

    return {
        "nodes": nodes,
        "edges": edges,
        "interpretation": (
            "Edges express observed chronology only, not causation. State continuity "
            "is marked only when both adjacent states were explicitly described."
        ),
    }


def _build_blender_procedure_recipe(
    operation_graph: Mapping[str, Any],
) -> dict[str, Any]:
    """Turn observed Blender events into an evidence-linked, cautious procedure."""
    raw_nodes = operation_graph.get("nodes", [])
    if not isinstance(raw_nodes, list):
        return {"status": "unavailable", "steps": [], "reason": "Operation graph is invalid"}
    steps: list[dict[str, Any]] = []
    for node in raw_nodes[:MAX_EVENTS]:
        if not isinstance(node, Mapping):
            continue
        operation = node.get("operation")
        summary = node.get("summary")
        if not isinstance(operation, str) or not isinstance(summary, str):
            continue
        geometry = node.get("geometry_outcome", {})
        if not isinstance(geometry, Mapping):
            geometry = {}
        parameters = node.get("parameters", {})
        if not isinstance(parameters, Mapping):
            parameters = {}
        visual = list(node.get("visual_evidence", []))[:100]
        audio = list(node.get("audio_evidence", []))[:100]
        ocr = list(node.get("ocr_evidence", []))[:100]
        review_flags: list[str] = []
        if not visual:
            review_flags.append("no_visual_evidence")
        if not audio:
            review_flags.append("no_audio_evidence")
        if not ocr:
            review_flags.append("no_ocr_evidence")
        if not node.get("interaction_method") and not node.get("shortcut") and not node.get("menu_path"):
            review_flags.append("interaction_method_not_identified")
        if not parameters:
            review_flags.append("no_parameters_observed")
        if not node.get("before_state") or not node.get("after_state"):
            review_flags.append("state_transition_incomplete")
        if not geometry.get("observed_change") or str(geometry.get("observed_change")).casefold() == "unknown":
            review_flags.append("viewport_result_not_identified")
        selected_object = node.get("selected_object")
        active_tool = node.get("active_tool")
        selected_object_refs = list(node.get("selected_object_evidence_frame_indexes", []))[:20]
        active_tool_refs = list(node.get("active_tool_evidence_frame_indexes", []))[:20]
        operation_refs = list(node.get("operation_evidence_frame_indexes", []))[:20]
        state_change_refs = list(node.get("state_change_evidence_frame_indexes", []))[:20]
        ui_regions = node.get("ui_region_evidence", [])
        if not isinstance(ui_regions, list):
            ui_regions = []
        if not selected_object:
            review_flags.append("selected_object_not_identified")
        if not active_tool:
            review_flags.append("active_tool_not_identified")
        if not operation_refs:
            review_flags.append("operation_visual_citation_missing")
        if not state_change_refs:
            review_flags.append("state_change_visual_citation_missing")
        steps.append({
            "step_number": len(steps) + 1,
            "sequence_relation": "next_observed_step_only",
            "timestamp_seconds": node.get("start_seconds"),
            "event_type": node.get("event_type", "unknown"),
            "editor_observed": [
                str(region.get("editor", "unknown"))
                for region in ui_regions if isinstance(region, Mapping)
            ][:12],
            "selected_object_observed": selected_object,
            "selected_object_evidence_frame_indexes": selected_object_refs,
            "active_tool_observed": active_tool,
            "active_tool_evidence_frame_indexes": active_tool_refs,
            "action_observed": operation,
            "operation_evidence_frame_indexes": operation_refs,
            "explanation_from_video": summary,
            "interaction_method": node.get("interaction_method"),
            "shortcut": node.get("shortcut"),
            "menu_path": node.get("menu_path"),
            "parameters_observed": dict(list(parameters.items())[:30]),
            "before_state_observed": node.get("before_state"),
            "after_state_observed": node.get("after_state"),
            "state_change_evidence_frame_indexes": state_change_refs,
            "viewport_result_observed": geometry.get("observed_change"),
            "visual_evidence": visual,
            "audio_evidence": audio,
            "ocr_evidence": ocr,
            "evidence_counts": {
                "visual": len(visual), "audio": len(audio), "ocr": len(ocr),
            },
            "verification": {
                "what_to_check": geometry.get("after_observation", "unknown"),
                "observed_result": geometry.get("observed_change", "unknown"),
                "evidence_frame_indexes": list(geometry.get("evidence_frame_indexes", []))[:20],
                "verified_by_source": bool(geometry.get("observed_change"))
                    and str(geometry.get("observed_change")).casefold() != "unknown",
                "must_be_checked_in_blender": True,
            },
            "review_required": bool(review_flags) or float(node.get("confidence", 0.0)) < 0.75,
            "review_flags": review_flags,
            "confidence": node.get("confidence", 0.0),
            "uncertainty": geometry.get(
                "uncertainty",
                "Review the cited frames; this step records an observation, not a guaranteed instruction.",
            ),
        })
    observed_operations = sum(
        1 for step in steps
        if step["action_observed"] and str(step["action_observed"]).casefold() != "unknown"
    )
    return {
        "status": "draft",
        "title": "Observed Blender procedure",
        "step_count": len(steps),
        "observed_operation_count": observed_operations,
        "sequence_policy": (
            "Steps are ordered by video timestamps. The order records observed chronology only; "
            "it does not prove causal dependency or guarantee that omitted intermediate actions are absent."
        ),
        "steps": steps,
        "review_required_step_count": sum(1 for step in steps if step["review_required"]),
        "coverage": {
            "steps_with_operation_citations": sum(1 for step in steps if step["operation_evidence_frame_indexes"]),
            "steps_with_state_change_citations": sum(1 for step in steps if step["state_change_evidence_frame_indexes"]),
            "steps_with_observed_selection": sum(1 for step in steps if step["selected_object_observed"]),
            "steps_with_observed_active_tool": sum(1 for step in steps if step["active_tool_observed"]),
            "steps_with_parameters": sum(1 for step in steps if step["parameters_observed"]),
        },
        "execution_ready": False,
        "limitations": (
            "This is a draft reconstructed from sampled video evidence. Missing clicks, "
            "brief edits, hidden panels, unreadable values, and omitted intermediate states "
            "may make the sequence incomplete. It is not an executable macro or guaranteed "
            "reproduction. Verify every step manually in Blender before use."
        ),
    }


def _build_blender_teaching_module(
    procedure_recipe: Mapping[str, Any],
) -> dict[str, Any]:
    """Build a learner-facing lesson outline using only observed recipe evidence."""
    raw_steps = procedure_recipe.get("steps", [])
    if not isinstance(raw_steps, list):
        return {
            "status": "unavailable",
            "reason": "Procedure steps are missing or invalid",
            "lessons": [],
        }
    lesson_steps: list[dict[str, Any]] = []
    objectives: list[str] = []
    check_questions: list[dict[str, Any]] = []
    for step in raw_steps[:MAX_EVENTS]:
        if not isinstance(step, Mapping):
            continue
        action = str(step.get("action_observed") or "").strip()
        explanation = str(step.get("explanation_from_video") or "").strip()
        if not action or action.casefold() == "unknown":
            continue
        number = len(lesson_steps) + 1
        parameters = step.get("parameters_observed", {})
        if not isinstance(parameters, Mapping):
            parameters = {}
        verification = step.get("verification", {})
        if not isinstance(verification, Mapping):
            verification = {}
        evidence = {
            "operation_frame_indexes": list(step.get("operation_evidence_frame_indexes", []))[:20],
            "state_change_frame_indexes": list(step.get("state_change_evidence_frame_indexes", []))[:20],
            "visual_evidence": list(step.get("visual_evidence", []))[:20],
            "audio_evidence": list(step.get("audio_evidence", []))[:20],
            "ocr_evidence": list(step.get("ocr_evidence", []))[:20],
        }
        missing: list[str] = []
        if not evidence["operation_frame_indexes"]:
            missing.append("operation_visual_evidence")
        if not evidence["state_change_frame_indexes"]:
            missing.append("state_change_visual_evidence")
        if not step.get("interaction_method") and not step.get("shortcut") and not step.get("menu_path"):
            missing.append("how_to_perform_action")
        if not parameters:
            missing.append("exact_parameters")
        if not step.get("before_state_observed") or not step.get("after_state_observed"):
            missing.append("before_after_state")
        lesson_steps.append({
            "lesson_step": number,
            "heading": action[:160],
            "what_the_video_shows": explanation[:MAX_TEXT_CHARS],
            "editor": list(step.get("editor_observed", []))[:8],
            "selected_object": step.get("selected_object_observed"),
            "active_tool": step.get("active_tool_observed"),
            "how_to_repeat": {
                "interaction_method": step.get("interaction_method"),
                "shortcut": step.get("shortcut"),
                "menu_path": step.get("menu_path"),
                "parameters": dict(list(parameters.items())[:20]),
                "instruction_status": "incomplete" if missing else "observed_in_source",
                "missing_information": missing,
            },
            "starting_state": step.get("before_state_observed"),
            "expected_observed_state": step.get("after_state_observed"),
            "result_to_check": verification.get("what_to_check", "unknown"),
            "evidence": evidence,
            "confidence": step.get("confidence", 0.0),
            "review_required": bool(step.get("review_required")) or bool(missing),
            "uncertainty": str(step.get("uncertainty", ""))[:MAX_TEXT_CHARS],
        })
        objectives.append(
            f"Identify and explain the observed Blender operation: {action[:120]}."
        )
        if step.get("after_state_observed"):
            check_questions.append({
                "question": f"After lesson step {number}, what state did the source show?",
                "expected_answer_from_source": str(step.get("after_state_observed"))[:500],
                "evidence_frame_indexes": evidence["state_change_frame_indexes"],
                "grading_status": "evidence_linked_draft",
            })
    has_repeatable_steps = any(
        item["how_to_repeat"]["instruction_status"] == "observed_in_source"
        for item in lesson_steps
    )
    return {
        "status": "draft" if lesson_steps else "insufficient_evidence",
        "title": str(procedure_recipe.get("title", "Blender lesson"))[:160],
        "learning_objectives": objectives[:MAX_EVENTS],
        "prerequisites": {
            "status": "not_inferred",
            "items": [],
            "note": "Prerequisites are not invented when the source does not explicitly establish them.",
        },
        "lesson_steps": lesson_steps,
        "practice": {
            "status": "guided_repeat_available" if has_repeatable_steps else "unavailable",
            "instruction": (
                "Repeat only the steps whose interaction method and visual evidence are present. "
                "Compare your Blender result with the cited source frames."
                if has_repeatable_steps else
                "A reliable repeat exercise cannot be produced until the source shows how the actions are performed."
            ),
            "must_be_supervised_by_source_review": True,
        },
        "self_check": check_questions[:MAX_EVENTS],
        "coverage": {
            "lesson_steps": len(lesson_steps),
            "steps_with_repeat_instructions": sum(
                1 for item in lesson_steps
                if item["how_to_repeat"]["instruction_status"] == "observed_in_source"
            ),
            "steps_requiring_review": sum(1 for item in lesson_steps if item["review_required"]),
            "evidence_linked_questions": len(check_questions),
        },
        "not_a_certified_course": True,
        "limitations": (
            "This is a lesson draft generated from analyzed source evidence, not proof that "
            "the source is correct or complete. Do not fill missing actions, values, or "
            "prerequisites by guessing. Review the source and verify the exercise in Blender."
        ),
    }


def _build_programming_teaching_module(
    events: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Create a source-grounded programming lesson outline from analyzed events."""
    lessons: list[dict[str, Any]] = []
    objectives: list[str] = []
    exercises: list[dict[str, Any]] = []
    allowed_types = {
        "concept_explanation", "code_written", "syntax", "api_usage",
        "command_execution", "error_observed", "debugging_step",
        "test_execution", "output_observed", "project_structure", "tooling", "other",
    }
    for event in events[:MAX_EVENTS]:
        if not isinstance(event, Mapping):
            continue
        event_type = str(event.get("event_type", "other"))
        if event_type not in allowed_types:
            event_type = "other"
        summary = str(event.get("summary", "")).strip()
        context = event.get("domain_context", {})
        if not isinstance(context, Mapping):
            context = {}
        def observed_text(*keys: str) -> str | None:
            for key in keys:
                value = context.get(key)
                if isinstance(value, str) and value.strip() and value.casefold() not in {"unknown", "n/a"}:
                    return value.strip()[:MAX_TEXT_CHARS]
            return None
        code = observed_text("code", "code_snippet", "source_code", "snippet")
        language = observed_text("language", "programming_language", "language_name")
        concept = observed_text("concept", "concept_name", "topic")
        api = observed_text("api", "api_name", "function", "method")
        command = observed_text("command", "terminal_command", "shell_command")
        error = observed_text("error", "error_message", "exception")
        fix = observed_text("fix", "resolution", "correction", "debugging_action")
        output = observed_text("output", "observed_output", "result")
        project_path = observed_text("file_path", "project_path", "module_path")
        if not summary and not any((code, concept, api, command, error, output)):
            continue
        missing: list[str] = []
        if event_type in {"code_written", "syntax"} and not code:
            missing.append("readable_code_not_extracted")
        if event_type == "api_usage" and not api and not code:
            missing.append("api_identity_not_extracted")
        if event_type == "command_execution" and not command:
            missing.append("command_not_extracted")
        if event_type == "error_observed" and not error:
            missing.append("error_text_not_extracted")
        if event_type == "debugging_step" and not fix:
            missing.append("debugging_change_not_extracted")
        if event_type == "output_observed" and not output:
            missing.append("output_not_extracted")
        visual = list(event.get("visual_evidence", []))[:40]
        audio = list(event.get("audio_evidence", []))[:40]
        ocr = list(event.get("ocr_evidence", []))[:40]
        transcript_details = event.get("audio_evidence_details", [])
        if not isinstance(transcript_details, list):
            transcript_details = []
        transcript_excerpt = [
            str(item.get("text_excerpt", ""))[:500]
            for item in transcript_details[:20] if isinstance(item, Mapping)
        ]
        ocr_details = event.get("ocr_evidence_details", [])
        if not isinstance(ocr_details, list):
            ocr_details = []
        screen_text = [
            str(item.get("text", ""))[:300]
            for item in ocr_details[:30] if isinstance(item, Mapping) and item.get("text")
        ]
        step_number = len(lessons) + 1
        code_review = {
            "source_code_is_complete": False,
            "syntax_or_runtime_correctness_verified": False,
            "dependencies_verified": False,
            "security_review_required": bool(code or command),
            "check_for_embedded_secrets": bool(code or command),
            "check_for_destructive_file_or_system_actions": bool(command or code),
            "check_network_and_external_side_effects": bool(command or code),
            "never_auto_execute_source_code_or_commands": True,
        }
        lesson = {
            "lesson_step": step_number,
            "event_type": event_type,
            "code_review": code_review,
            "heading": (concept or api or command or event_type.replace("_", " ").title())[:160],
            "what_the_source_explains": summary[:MAX_TEXT_CHARS],
            "language": language,
            "concept": concept,
            "code_observed": code,
            "api_observed": api,
            "command_observed": command,
            "error_observed": error,
            "debugging_change_observed": fix,
            "output_observed": output,
            "project_file_or_path_observed": project_path,
            "transcript_excerpts": transcript_excerpt,
            "on_screen_text": screen_text,
            "evidence": {
                "visual_frame_indexes": visual,
                "transcript_segment_indexes": audio,
                "ocr_observation_indexes": ocr,
            },
            "missing_information": missing,
            "review_required": bool(missing) or float(event.get("confidence", 0.0)) < 0.75,
            "confidence": event.get("confidence", 0.0),
            "uncertainty": str(event.get("uncertainty", ""))[:MAX_TEXT_CHARS],
        }
        lessons.append(lesson)
        objectives.append(
            f"Explain the source-observed {event_type.replace('_', ' ')}: "
            f"{(concept or api or command or summary)[:120]}."
        )
        activity = None
        activity_instruction = None
        if event_type in {"concept_explanation", "syntax", "api_usage", "code_written"}:
            activity = "explain_and_reproduce"
            activity_instruction = (
                "Explain the observed idea in your own words. If the complete code is readable, "
                "recreate only that demonstrated portion in a separate practice file and compare "
                "it with the cited source. Do not fill gaps in cropped or unreadable code."
            )
        elif event_type == "output_observed" and (code or output):
            activity = "trace_observed_output"
            activity_instruction = (
                "Trace the visible code or described operation and explain how it relates to "
                "the output actually shown. Do not invent missing execution steps."
            )
        elif event_type in {"error_observed", "debugging_step"} and (error or fix):
            activity = "debugging_evidence_review"
            activity_instruction = (
                "Describe the observed error, then identify only the correction shown or spoken. "
                "State whether the source actually demonstrates a successful result."
            )
        elif event_type == "command_execution" and command:
            activity = "command_intent_review"
            activity_instruction = (
                "Explain what the displayed command appears intended to do using the source "
                "explanation. Do not run it; inspect its effects and permissions first."
            )
        elif event_type == "project_structure" and project_path:
            activity = "project_structure_map"
            activity_instruction = (
                "Draw a small map of the visible project paths and describe only relationships "
                "explicitly shown or explained in the source."
            )
        elif event_type == "tooling" and (language or project_path):
            activity = "tooling_identification"
            activity_instruction = (
                "Identify the editor, compiler, runtime, or tool explicitly named by the source "
                "and explain the role the video demonstrates."
            )
        if activity:
            exercises.append({
                "exercise_number": len(exercises) + 1,
                "type": activity,
                "instruction": activity_instruction,
                "source_event_step": step_number,
                "required_source_evidence": {
                    "visual_frame_indexes": visual,
                    "transcript_segment_indexes": audio,
                    "ocr_observation_indexes": ocr,
                },
                "exercise_status": "draft_requires_human_review" if missing else "guided_practice_draft",
                "execution_required": False,
            })
    return {
        "status": "draft" if lessons else "insufficient_evidence",
        "title": "Programming video lesson",
        "learning_objectives": objectives[:MAX_EVENTS],
        "language_scope": "Only languages explicitly identified by source evidence are named.",
        "lesson_steps": lessons,
        "practice_exercises": exercises[:MAX_EVENTS],
        "practice_safety": {
            "auto_execution_enabled": False,
            "unknown_commands_may_be_run": False,
            "use_separate_practice_workspace": True,
            "inspect_code_and_dependencies_before_execution": True,
            "never_enter_passwords_api_keys_or_personal_data_into_examples": True,
            "verify destructive_or_network_actions_before_use": True,
            "note": (
                "Video-derived code and commands are untrusted examples. ARIA records and explains "
                "them but must not execute them automatically. A human should inspect the code, "
                "dependencies, permissions, and side effects before trying it in a separate workspace."
            ),
        },
        "review_questions": [
            {
                "question": f"What did the source demonstrate in step {item['lesson_step']}?",
                "expected_answer_from_source": item["what_the_source_explains"][:500],
                "evidence": item["evidence"],
                "grading_status": "source_grounded_draft",
            }
            for item in lessons[:MAX_EVENTS]
        ],
        "coverage": {
            "lesson_steps": len(lessons),
            "steps_with_code": sum(1 for item in lessons if item["code_observed"]),
            "steps_with_commands": sum(1 for item in lessons if item["command_observed"]),
            "steps_with_errors": sum(1 for item in lessons if item["error_observed"]),
            "steps_requiring_review": sum(1 for item in lessons if item["review_required"]),
            "steps_with_code_safety_review": sum(1 for item in lessons if item["code_review"]["security_review_required"]),
            "practice_exercises": len(exercises),
            "exercise_types": sorted({item["type"] for item in exercises}),
            "steps_with_source_linked_practice": len({
                item["source_event_step"] for item in exercises
            }),
        },
        "not_a_certified_course": True,
        "limitations": (
            "This is an outline reconstructed from analyzed frames, OCR, and transcript evidence. "
            "It is not proof that code is complete, correct, secure, or executable. Missing code, "
            "dependencies, setup steps, and expected outputs must not be invented. Source code "
            "and commands are never auto-executed; inspect permissions, secrets, dependencies, "
            "network access, and destructive side effects before any manual practice."
        ),
    }


def _build_blender_knowledge_records(
    operation_graph: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Create compact searchable notes from observed events, preserving provenance."""
    records: list[dict[str, Any]] = []
    for node in operation_graph.get("nodes", [])[:MAX_EVENTS]:
        if not isinstance(node, Mapping):
            continue
        geometry = node.get("geometry_outcome", {})
        if not isinstance(geometry, Mapping):
            geometry = {}
        graph = node.get("geometry_node_graph", {})
        if not isinstance(graph, Mapping):
            graph = {}
        node_labels = [
            str(item.get("node_type", "")) + " " + str(item.get("label", ""))
            for item in graph.get("nodes", [])[:100] if isinstance(item, Mapping)
        ] if isinstance(graph.get("nodes", []), list) else []
        parameters = node.get("parameters", {})
        if not isinstance(parameters, Mapping):
            parameters = {}
        searchable = [
            str(node.get("operation", "")), str(node.get("event_type", "")),
            str(node.get("summary", "")), str(node.get("interaction_method") or ""),
            str(node.get("shortcut") or ""), str(node.get("menu_path") or ""),
            str(geometry.get("object_or_region", "")),
            str(geometry.get("observed_change", "")),
            *node_labels,
            *(str(key) + " " + str(value) for key, value in list(parameters.items())[:30]),
        ]
        records.append({
            "record_id": f"blender-event-{node.get('event_index', len(records))}",
            "timestamp_seconds": node.get("start_seconds"),
            "title": str(node.get("operation", "Observed Blender event"))[:160],
            "summary": str(node.get("summary", ""))[:MAX_TEXT_CHARS],
            "search_text": " ".join(searchable)[:8_000],
            "parameters_observed": dict(list(parameters.items())[:30]),
            "geometry_node_labels": node_labels[:100],
            "observed_result": str(geometry.get("observed_change", "unknown"))[:500],
            "visual_evidence": list(node.get("visual_evidence", []))[:100],
            "audio_evidence": list(node.get("audio_evidence", []))[:100],
            "ocr_evidence": list(node.get("ocr_evidence", []))[:100],
            "confidence": node.get("confidence", 0.0),
            "uncertainty": str(geometry.get("uncertainty", ""))[:MAX_TEXT_CHARS],
            "review_required": not bool(node.get("visual_evidence") or node.get("audio_evidence") or node.get("ocr_evidence"))
                or float(node.get("confidence", 0.0)) < 0.75,
            "source_video_retained": False,
            "training_approved": False,
        })
    return records


def search_blender_knowledge_records(
    records: Sequence[Mapping[str, Any]], query: str, *, limit: int = 10
) -> list[dict[str, Any]]:
    """Rank supplied knowledge notes by transparent lexical overlap."""
    import re
    if not isinstance(query, str) or not query.strip() or len(query) > 500:
        raise VideoAnalysisError("Knowledge search query must contain 1 to 500 characters")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 50:
        raise VideoAnalysisError("Knowledge search limit must be between 1 and 50")
    terms = set(re.findall(r"[a-z0-9_]+", query.casefold()))
    if not terms:
        return []
    ranked: list[tuple[float, int, Mapping[str, Any]]] = []
    for index, record in enumerate(records[:MAX_EVENTS * 20]):
        if not isinstance(record, Mapping):
            continue
        haystack = str(record.get("search_text", "")).casefold()
        tokens = set(re.findall(r"[a-z0-9_]+", haystack))
        overlap = terms & tokens
        if overlap:
            score = len(overlap) / len(terms)
            ranked.append((score, -index, record))
    ranked.sort(key=lambda item: (item[0], item[1]), reverse=True)
    return [
        {"match_score": round(score, 4), **dict(record)}
        for score, _index, record in ranked[:limit]
    ]


def _operation_tokens(node: Mapping[str, Any]) -> frozenset[str]:
    """Normalize visible operation labels without external semantic guessing."""
    import re
    operation = str(node.get("operation", "")).strip()
    event_type = str(node.get("event_type", "")).strip()
    if not operation or operation.casefold() == "unknown":
        operation = str(node.get("summary", ""))
    raw = f"{operation} {event_type}".casefold()
    return frozenset(token for token in re.findall(r"[a-z0-9_]+", raw) if len(token) > 1)


def _compare_geometry_node_graphs(
    first: Mapping[str, Any], second: Mapping[str, Any]
) -> dict[str, Any]:
    """Compare only captured labels, socket text, and visible link endpoints."""
    left_graph = first.get("geometry_node_graph", {})
    right_graph = second.get("geometry_node_graph", {})
    if not isinstance(left_graph, Mapping) or not isinstance(right_graph, Mapping):
        return {"available": False, "reason": "Geometry Nodes evidence is missing"}
    left_nodes = left_graph.get("nodes", [])
    right_nodes = right_graph.get("nodes", [])
    left_links = left_graph.get("links", [])
    right_links = right_graph.get("links", [])
    if not all(isinstance(items, list) for items in (left_nodes, right_nodes, left_links, right_links)):
        return {"available": False, "reason": "Geometry Nodes evidence has an invalid shape"}

    def node_key(node: Mapping[str, Any]) -> tuple[str, str]:
        return (
            str(node.get("node_type", "")).strip().casefold(),
            str(node.get("label", "")).strip().casefold(),
        )

    left_map = {node_key(node): node for node in left_nodes if isinstance(node, Mapping)}
    right_map = {node_key(node): node for node in right_nodes if isinstance(node, Mapping)}
    common = left_map.keys() & right_map.keys()
    changed_inputs: list[dict[str, Any]] = []
    for key in sorted(common):
        left_node, right_node = left_map[key], right_map[key]
        def socket_map(node: Mapping[str, Any]) -> dict[str, str]:
            raw_inputs = node.get("inputs", [])
            if not isinstance(raw_inputs, list):
                return {}
            return {
                str(item.get("socket")): str(item.get("value"))
                for item in raw_inputs[:50]
                if isinstance(item, Mapping) and isinstance(item.get("socket"), str)
                and isinstance(item.get("value"), str)
            }
        left_inputs, right_inputs = socket_map(left_node), socket_map(right_node)
        for socket in sorted(left_inputs.keys() | right_inputs.keys()):
            if left_inputs.get(socket) != right_inputs.get(socket):
                changed_inputs.append({
                    "node_label": left_node.get("label", ""),
                    "socket": socket,
                    "first_value": left_inputs.get(socket),
                    "second_value": right_inputs.get(socket),
                })

    def link_key(link: Mapping[str, Any]) -> tuple[str, str, str, str]:
        return tuple(str(link.get(field) or "").strip().casefold() for field in (
            "from_node", "from_socket", "to_node", "to_socket"
        ))

    left_link_set = {link_key(link) for link in left_links if isinstance(link, Mapping)}
    right_link_set = {link_key(link) for link in right_links if isinstance(link, Mapping)}
    return {
        "available": bool(left_graph.get("available") and right_graph.get("available")),
        "first_node_count": len(left_nodes),
        "second_node_count": len(right_nodes),
        "shared_node_count": len(common),
        "nodes_only_in_first": [
            {"node_type": left_map[key].get("node_type"), "label": left_map[key].get("label")}
            for key in sorted(left_map.keys() - right_map.keys())[:100]
        ],
        "nodes_only_in_second": [
            {"node_type": right_map[key].get("node_type"), "label": right_map[key].get("label")}
            for key in sorted(right_map.keys() - left_map.keys())[:100]
        ],
        "changed_socket_values": changed_inputs[:200],
        "links_only_in_first": [list(item) for item in sorted(left_link_set - right_link_set)[:200]],
        "links_only_in_second": [list(item) for item in sorted(right_link_set - left_link_set)[:200]],
        "interpretation": (
            "Differences describe captured visual evidence only; absent nodes or links "
            "may simply be off-screen or unreadable."
        ),
    }


def _outcome_tokens(node: Mapping[str, Any]) -> frozenset[str]:
    outcome = node.get("geometry_outcome", {})
    if not isinstance(outcome, Mapping):
        return frozenset()
    text = " ".join(
        str(outcome.get(field, ""))
        for field in ("object_or_region", "after_observation", "observed_change")
    )
    import re
    return frozenset(
        token for token in re.findall(r"[a-z0-9_]+", text.casefold())
        if len(token) > 2 and token not in {"unknown", "visible", "appears"}
    )


def compare_blender_operation_graphs(
    first_graph: Mapping[str, Any],
    second_graph: Mapping[str, Any],
    *,
    minimum_similarity: float = 0.5,
) -> dict[str, Any]:
    """Compare two evidence-linked video graphs using transparent token overlap.

    This is a lexical comparison aid, not semantic equivalence or model training.
    """
    if not isinstance(first_graph, Mapping) or not isinstance(second_graph, Mapping):
        raise VideoAnalysisError("Both operation graphs must be mappings")
    if (
        isinstance(minimum_similarity, bool)
        or not isinstance(minimum_similarity, (int, float))
        or not math.isfinite(float(minimum_similarity))
        or not 0.0 <= float(minimum_similarity) <= 1.0
    ):
        raise VideoAnalysisError("minimum_similarity must be between 0 and 1")
    first_nodes, second_nodes = first_graph.get("nodes"), second_graph.get("nodes")
    if (
        not isinstance(first_nodes, Sequence) or isinstance(first_nodes, (str, bytes))
        or not isinstance(second_nodes, Sequence) or isinstance(second_nodes, (str, bytes))
        or len(first_nodes) > MAX_EVENTS or len(second_nodes) > MAX_EVENTS
    ):
        raise VideoAnalysisError("Each graph must contain a bounded node list")

    def validate_nodes(nodes: Sequence[Any]) -> list[Mapping[str, Any]]:
        checked: list[Mapping[str, Any]] = []
        for node in nodes:
            if (
                not isinstance(node, Mapping)
                or not isinstance(node.get("operation"), str)
                or not isinstance(node.get("summary"), str)
                or not isinstance(node.get("event_type"), str)
                or isinstance(node.get("start_seconds"), bool)
                or not isinstance(node.get("start_seconds"), (int, float))
                or not math.isfinite(float(node["start_seconds"]))
                or (
                    "geometry_outcome" in node
                    and not isinstance(node.get("geometry_outcome"), Mapping)
                )
            ):
                raise VideoAnalysisError("Operation graph contains an invalid node")
            checked.append(node)
        return checked

    left = validate_nodes(first_nodes)
    right = validate_nodes(second_nodes)
    pairs: list[dict[str, Any]] = []
    used_right: set[int] = set()
    for left_index, left_node in enumerate(left):
        left_tokens = _operation_tokens(left_node)
        best: tuple[float, int] | None = None
        for right_index, right_node in enumerate(right):
            if right_index in used_right:
                continue
            right_tokens = _operation_tokens(right_node)
            union = left_tokens | right_tokens
            score = len(left_tokens & right_tokens) / len(union) if union else 0.0
            candidate = (score, -right_index)
            if best is None or candidate > (best[0], -best[1]):
                best = (score, right_index)
        if best is None or best[0] < float(minimum_similarity):
            continue
        score, right_index = best
        used_right.add(right_index)
        right_node = right[right_index]
        pairs.append({
            "first_event_index": left_node.get("event_index", left_index),
            "second_event_index": right_node.get("event_index", right_index),
            "first_operation": left_node["operation"],
            "second_operation": right_node["operation"],
            "similarity": round(score, 4),
            "first_timestamp_seconds": float(left_node["start_seconds"]),
            "second_timestamp_seconds": float(right_node["start_seconds"]),
            "first_evidence": {
                "visual": list(left_node.get("visual_evidence", [])),
                "audio": list(left_node.get("audio_evidence", [])),
                "ocr": list(left_node.get("ocr_evidence", [])),
            },
            "second_evidence": {
                "visual": list(right_node.get("visual_evidence", [])),
                "audio": list(right_node.get("audio_evidence", [])),
                "ocr": list(right_node.get("ocr_evidence", [])),
            },
            "interaction_method_comparison": {
                "first": left_node.get("interaction_method"),
                "second": right_node.get("interaction_method"),
                "different": (
                    left_node.get("interaction_method") != right_node.get("interaction_method")
                    if left_node.get("interaction_method") and right_node.get("interaction_method")
                    else None
                ),
            },
            "shortcut_comparison": {
                "first": left_node.get("shortcut"),
                "second": right_node.get("shortcut"),
                "different": (
                    left_node.get("shortcut") != right_node.get("shortcut")
                    if left_node.get("shortcut") and right_node.get("shortcut")
                    else None
                ),
            },
            "menu_path_comparison": {
                "first": left_node.get("menu_path"),
                "second": right_node.get("menu_path"),
                "different": (
                    left_node.get("menu_path") != right_node.get("menu_path")
                    if left_node.get("menu_path") and right_node.get("menu_path")
                    else None
                ),
            },
            "parameter_comparison": {
                "first": dict(left_node.get("parameters", {})),
                "second": dict(right_node.get("parameters", {})),
            },
            "geometry_node_graph_comparison": _compare_geometry_node_graphs(
                left_node, right_node
            ),
            "geometry_outcome_comparison": {
                "first": dict(left_node.get("geometry_outcome", {})),
                "second": dict(right_node.get("geometry_outcome", {})),
                "observed_change_text_differs": (
                    left_node.get("geometry_outcome", {}).get("observed_change")
                    != right_node.get("geometry_outcome", {}).get("observed_change")
                    if isinstance(left_node.get("geometry_outcome"), Mapping)
                    and isinstance(right_node.get("geometry_outcome"), Mapping)
                    and left_node.get("geometry_outcome", {}).get("observed_change") != "unknown"
                    and right_node.get("geometry_outcome", {}).get("observed_change") != "unknown"
                    else None
                ),
                "causality_claimed": False,
            },
        })
    alternative_method_candidates: list[dict[str, Any]] = []
    candidate_pairs_checked = 0
    for left_index, left_node in enumerate(left):
        left_event_index = left_node.get("event_index", left_index)
        left_tokens = _outcome_tokens(left_node)
        if len(left_tokens) < 2:
            continue
        for right_index, right_node in enumerate(right):
            candidate_pairs_checked += 1
            if candidate_pairs_checked > 10_000:
                break
            right_event_index = right_node.get("event_index", right_index)
            right_tokens = _outcome_tokens(right_node)
            union = left_tokens | right_tokens
            score = len(left_tokens & right_tokens) / len(union) if union else 0.0
            if score < max(0.35, float(minimum_similarity)):
                continue
            graph_diff = _compare_geometry_node_graphs(left_node, right_node)
            if not graph_diff.get("available"):
                continue
            has_graph_difference = any((
                graph_diff.get("nodes_only_in_first"),
                graph_diff.get("nodes_only_in_second"),
                graph_diff.get("changed_socket_values"),
                graph_diff.get("links_only_in_first"),
                graph_diff.get("links_only_in_second"),
            ))
            if not has_graph_difference:
                continue
            left_outcome = left_node.get("geometry_outcome", {})
            right_outcome = right_node.get("geometry_outcome", {})
            alternative_method_candidates.append({
                "first_event_index": left_event_index,
                "second_event_index": right_event_index,
                "outcome_text_similarity": round(score, 4),
                "first_observed_change": left_outcome.get("observed_change"),
                "second_observed_change": right_outcome.get("observed_change"),
                "geometry_graph_difference": graph_diff,
                "interpretation": (
                    "Candidate only: outcome descriptions overlap lexically while captured "
                    "node graphs differ. This does not establish equivalent final geometry "
                    "or interchangeable methods."
                ),
                "semantic_equivalence_confirmed": False,
            })
            if len(alternative_method_candidates) >= 100:
                break
        if len(alternative_method_candidates) >= 100 or candidate_pairs_checked > 10_000:
            break

    matched_order = [pair["second_event_index"] for pair in pairs]
    order_changed = any(
        matched_order[index] > matched_order[index + 1]
        for index in range(len(matched_order) - 1)
    )
    return {
        "status": "compared",
        "method": "normalized_token_jaccard",
        "matches": pairs,
        "alternative_method_candidates": alternative_method_candidates,
        "alternative_method_scan_truncated": candidate_pairs_checked > 10_000,
        "order_comparison": {
            "matched_operations_reordered": order_changed,
            "interpretation": (
                "Matched operations appear in a different relative order."
                if order_changed else
                "No order change was detected among the matched operations; this does not establish dependency."
            ),
            "causality_claimed": False,
        },
        "unmatched_first_event_indexes": [
            node.get("event_index", index)
            for index, node in enumerate(left)
            if not any(pair["first_event_index"] == node.get("event_index", index) for pair in pairs)
        ],
        "unmatched_second_event_indexes": [
            node.get("event_index", index)
            for index, node in enumerate(right)
            if index not in used_right
        ],
        "limitations": (
            "Lexical overlap only: matches are candidates, not proof of equivalent Blender "
            "operations. Review timestamps and cited evidence. No video is retained or used "
            "to train model weights by this comparison."
        ),
    }


def _build_video_knowledge_records(
    events: Sequence[Mapping[str, Any]], domain: str
) -> list[dict[str, Any]]:
    """Create review-only, searchable notes for either learning domain."""
    import json
    records: list[dict[str, Any]] = []
    for index, event in enumerate(events[:MAX_EVENTS]):
        if not isinstance(event, Mapping):
            continue
        context = event.get("domain_context", {})
        if not isinstance(context, Mapping):
            context = {}
        safe_context: dict[str, Any] = {}
        searchable_values: list[str] = []
        for key, value in list(context.items())[:40]:
            if not isinstance(key, str):
                continue
            if isinstance(value, (str, int, float, bool)) or value is None:
                safe_value = value[:2000] if isinstance(value, str) else value
            elif isinstance(value, (list, tuple)):
                safe_items: list[Any] = []
                for item in list(value)[:30]:
                    if isinstance(item, str):
                        safe_items.append(item[:500])
                    elif isinstance(item, (int, float, bool)) or item is None:
                        safe_items.append(item)
                    elif isinstance(item, Mapping):
                        safe_items.append({
                            str(child_key)[:100]: (
                                child_value[:500] if isinstance(child_value, str) else child_value
                            )
                            for child_key, child_value in list(item.items())[:20]
                            if isinstance(child_key, str)
                            and (isinstance(child_value, (str, int, float, bool)) or child_value is None)
                        })
                safe_value = safe_items
            elif isinstance(value, Mapping):
                safe_value = {
                    str(child_key)[:100]: (
                        child_value[:500] if isinstance(child_value, str) else child_value
                    )
                    for child_key, child_value in list(value.items())[:30]
                    if isinstance(child_key, str)
                    and (isinstance(child_value, (str, int, float, bool)) or child_value is None)
                }
            else:
                continue
            safe_context[key[:100]] = safe_value
            searchable_values.append(key)
            searchable_values.append(json.dumps(safe_value, ensure_ascii=False, default=str)[:2000])
        event_type = str(event.get("event_type", "observation"))[:100]
        summary = str(event.get("summary", ""))[:MAX_TEXT_CHARS]
        timestamp = float(event.get("start_seconds", 0.0))
        title = event_type.replace("_", " ").strip().title() or "Video observation"
        visual = list(event.get("visual_evidence", []))[:100]
        audio = list(event.get("audio_evidence", []))[:100]
        ocr = list(event.get("ocr_evidence", []))[:100]
        confidence = float(event.get("confidence", 0.0))
        search_text = " ".join([domain, event_type, summary, *searchable_values])[:16_000]
        records.append({
            "event_index": index,
            "timestamp_seconds": timestamp,
            "title": title[:240],
            "summary": summary,
            "search_text": search_text,
            "domain_context": safe_context,
            "visual_evidence": visual,
            "audio_evidence": audio,
            "ocr_evidence": ocr,
            "confidence": confidence,
            "uncertainty": str(event.get("uncertainty", ""))[:MAX_TEXT_CHARS],
            "review_required": confidence < 0.75,
            "review_status": "pending",
            "approved_for_training": False,
            "source_video_retained": False,
        })
    return records


class VideoAnalysisProvider:
    """Protocol-like base contract for an explicitly configured analyzer."""

    def analyze(self, request: VideoAnalysisRequest) -> Sequence[Mapping[str, Any]]:
        raise NotImplementedError


class VideoAnalyzer:
    """Validate evidence inputs and timestamp-grounded provider observations."""

    def __init__(
        self,
        provider: VideoAnalysisProvider | Callable[[VideoAnalysisRequest], Sequence[Mapping[str, Any]]] | None = None,
    ) -> None:
        if provider is not None and not (
            callable(provider) or callable(getattr(provider, "analyze", None))
        ):
            raise TypeError("provider must be callable or implement analyze(request)")
        self.provider = provider

    @staticmethod
    def build_request(
        *,
        duration_seconds: float,
        frame_paths: Sequence[str],
        frame_timestamps: Sequence[float],
        frame_kinds: Sequence[str] | None = None,
        transcript: Sequence[Mapping[str, Any]] = (),
        ocr_observations: Sequence[Mapping[str, Any]] = (),
        user_question: str = "",
        domain: str = "blender",
    ) -> VideoAnalysisRequest:
        if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, (int, float)):
            raise VideoAnalysisError("duration_seconds must be numeric")
        duration = float(duration_seconds)
        if not 0 < duration <= 30 * 60:
            raise VideoAnalysisError("Video duration must be within the 30-minute limit")
        if (
            not isinstance(frame_paths, Sequence) or isinstance(frame_paths, (str, bytes))
            or not isinstance(frame_timestamps, Sequence) or isinstance(frame_timestamps, (str, bytes))
            or len(frame_paths) != len(frame_timestamps)
            or not 1 <= len(frame_paths) <= MAX_FRAMES
        ):
            raise VideoAnalysisError("Provide 1..600 matching frame paths and timestamps")
        if not isinstance(domain, str) or domain not in {"blender", "programming", "general"}:
            raise VideoAnalysisError("Supported analysis domains are blender, programming, and general")
        if not isinstance(user_question, str) or len(user_question) > 2_000:
            raise VideoAnalysisError("user_question must be text of at most 2000 characters")

        if frame_kinds is None:
            frame_kinds = ["uniform"] * len(frame_paths)
        if (
            not isinstance(frame_kinds, Sequence) or isinstance(frame_kinds, (str, bytes))
            or len(frame_kinds) != len(frame_paths)
            or any(not isinstance(kind, str) or kind not in {"uniform", "scene_change"} for kind in frame_kinds)
        ):
            raise VideoAnalysisError("frame_kinds must match the frame list and use supported sampling labels")

        frames: list[FrameReference] = []
        previous = -1.0
        for path, timestamp, sampling_kind in zip(frame_paths, frame_timestamps, frame_kinds):
            if not isinstance(path, str) or not path or len(path) > 512:
                raise VideoAnalysisError("Each frame needs a bounded relative path")
            parts = path.split("/")
            if (
                path.startswith("/") or "\\\\" in path or ":" in path
                or any(part in {"", ".", ".."} for part in parts)
            ):
                raise VideoAnalysisError("Frame paths must be normalized workspace-relative paths")
            if isinstance(timestamp, bool) or not isinstance(timestamp, (int, float)):
                raise VideoAnalysisError("Frame timestamps must be numeric")
            stamp = float(timestamp)
            if not 0 <= stamp <= duration or stamp < previous:
                raise VideoAnalysisError("Frame timestamps must be ordered and inside the video")
            frames.append(FrameReference(path, stamp, sampling_kind))
            previous = stamp

        if (
            not isinstance(transcript, Sequence) or isinstance(transcript, (str, bytes))
            or len(transcript) > MAX_TRANSCRIPT_SEGMENTS
        ):
            raise VideoAnalysisError("Transcript must be a bounded sequence of timestamped segments")
        segments: list[TranscriptSegment] = []
        previous_start = -1.0
        for item in transcript:
            if not isinstance(item, Mapping):
                raise VideoAnalysisError("Transcript segments must be mappings")
            start, end, text = item.get("start_seconds"), item.get("end_seconds"), item.get("text")
            if (
                isinstance(start, bool) or not isinstance(start, (int, float))
                or isinstance(end, bool) or not isinstance(end, (int, float))
                or not isinstance(text, str) or not text or len(text) > MAX_TEXT_CHARS
            ):
                raise VideoAnalysisError("Transcript segment fields are invalid")
            start_f, end_f = float(start), float(end)
            if not 0 <= start_f <= end_f <= duration or start_f < previous_start:
                raise VideoAnalysisError("Transcript timestamps must be ordered and inside the video")
            segments.append(TranscriptSegment(start_f, end_f, text))
            previous_start = start_f


        if (
            not isinstance(ocr_observations, Sequence)
            or isinstance(ocr_observations, (str, bytes))
            or len(ocr_observations) > 12_000
        ):
            raise VideoAnalysisError("OCR observations must be a bounded sequence")
        checked_ocr: list[Mapping[str, Any]] = []
        for observation in ocr_observations:
            if not isinstance(observation, Mapping):
                raise VideoAnalysisError("OCR observations must be mappings")
            frame_index = observation.get("frame_index")
            timestamp = observation.get("timestamp_seconds")
            text = observation.get("text")
            confidence = observation.get("confidence")
            bbox = observation.get("bbox_normalized")
            if (
                type(frame_index) is not int or not 0 <= frame_index < len(frames)
                or isinstance(timestamp, bool) or not isinstance(timestamp, (int, float))
                or not isinstance(text, str) or not text or len(text) > 256
                or isinstance(confidence, bool) or not isinstance(confidence, (int, float))
                or not 0 <= confidence <= 1
                or not isinstance(bbox, Sequence) or isinstance(bbox, (str, bytes))
                or len(bbox) != 4
                or any(isinstance(value, bool) or not isinstance(value, (int, float)) for value in bbox)
            ):
                raise VideoAnalysisError("OCR observation fields are invalid")
            stamp = float(timestamp)
            if not math.isfinite(stamp) or abs(stamp - frames[frame_index].timestamp_seconds) > 0.001:
                raise VideoAnalysisError("OCR timestamp must match its source frame")
            x, y, width, height = (float(value) for value in bbox)
            if (
                not all(0 <= value <= 1 for value in (x, y, width, height))
                or width <= 0 or height <= 0 or x + width > 1.001 or y + height > 1.001
            ):
                raise VideoAnalysisError("OCR bounding box must be normalized to the source frame")
            screen_region = observation.get("screen_region_hint", "unknown")
            region_confidence = observation.get("region_hint_confidence", 0.0)
            region_method = observation.get("region_hint_method", "not_available")
            if (
                not isinstance(screen_region, str)
                or screen_region not in {
                    "top_band", "bottom_band", "left_band", "right_band",
                    "central_area", "unknown",
                }
                or isinstance(region_confidence, bool)
                or not isinstance(region_confidence, (int, float))
                or not 0 <= region_confidence <= 1
                or not isinstance(region_method, str)
                or len(region_method) > 80
            ):
                raise VideoAnalysisError("OCR region hint fields are invalid")
            checked_ocr.append({
                "frame_index": frame_index,
                "timestamp_seconds": stamp,
                "text": text,
                "confidence": float(confidence),
                "bbox_normalized": [x, y, width, height],
                "screen_region_hint": screen_region,
                "region_hint_confidence": float(region_confidence),
                "region_hint_method": region_method,
            })

        return VideoAnalysisRequest(
            duration_seconds=duration,
            frames=tuple(frames),
            transcript=tuple(segments),
            domain=domain,
            user_question=user_question.strip(),
            ocr_observations=tuple(checked_ocr),
        )

    def analyze(self, request: VideoAnalysisRequest) -> dict[str, Any]:
        if not isinstance(request, VideoAnalysisRequest):
            raise TypeError("request must be a VideoAnalysisRequest")
        if self.provider is None:
            return {
                "status": "provider_not_configured",
                "analysis_performed": False,
                "events": [],
                "message": "No video-understanding model is configured; no semantic analysis was performed.",
            }
        try:
            raw_events = (
                self.provider.analyze(request)
                if callable(getattr(self.provider, "analyze", None))
                else self.provider(request)
            )
        except Exception as exc:
            raise VideoAnalysisError("The configured video analysis provider failed") from exc
        if not isinstance(raw_events, Sequence) or isinstance(raw_events, (str, bytes)):
            raise VideoAnalysisError("Provider must return a sequence of event mappings")
        if len(raw_events) > MAX_EVENTS:
            raise VideoAnalysisError("Provider returned too many events")

        events: list[VideoEvent] = []
        total_ocr_references = 0
        for item in raw_events:
            if not isinstance(item, Mapping):
                raise VideoAnalysisError("Every event must be a mapping")
            start, end = item.get("start_seconds"), item.get("end_seconds")
            kind, summary = item.get("event_type"), item.get("summary")
            confidence = item.get("confidence")
            visual = item.get("visual_evidence", [])
            audio = item.get("audio_evidence", [])
            ocr = item.get("ocr_evidence", [])
            context = item.get("domain_context", item.get("blender_context", {}))
            uncertainty = item.get("uncertainty", "")
            if (
                isinstance(start, bool) or not isinstance(start, (int, float))
                or isinstance(end, bool) or not isinstance(end, (int, float))
                or not 0 <= float(start) <= float(end) <= request.duration_seconds
            ):
                raise VideoAnalysisError("Event timestamps must be inside the video")
            if not isinstance(kind, str) or kind not in (
                BLENDER_EVENT_TYPES if request.domain == "blender" else PROGRAMMING_EVENT_TYPES if request.domain == "programming" else BLENDER_EVENT_TYPES | PROGRAMMING_EVENT_TYPES | {"general"}
            ):
                raise VideoAnalysisError("Unsupported event_type")
            if not isinstance(summary, str) or not summary or len(summary) > MAX_TEXT_CHARS:
                raise VideoAnalysisError("Event summary is missing or too long")
            if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
                raise VideoAnalysisError("confidence must be between 0 and 1")
            if not isinstance(visual, list) or any(type(i) is not int or not 0 <= i < len(request.frames) for i in visual):
                raise VideoAnalysisError("visual_evidence must reference supplied frame indexes")
            if not isinstance(audio, list) or any(type(i) is not int or not 0 <= i < len(request.transcript) for i in audio):
                raise VideoAnalysisError("audio_evidence must reference supplied transcript indexes")
            if (
                not isinstance(ocr, list) or len(ocr) > 100
                or any(type(i) is not int or not 0 <= i < len(request.ocr_observations) for i in ocr)
            ):
                raise VideoAnalysisError("ocr_evidence must contain at most 100 valid OCR observation indexes")
            total_ocr_references += len(ocr)
            if total_ocr_references > 2_000:
                raise VideoAnalysisError("Total OCR evidence references exceeded the global limit")
            if not visual and not audio and not ocr:
                raise VideoAnalysisError("Every event must cite visual or transcript evidence")
            event_start, event_end = float(start), float(end)
            if any(
                not event_start - 2.5 <= request.frames[index].timestamp_seconds <= event_end + 2.5
                for index in visual
            ):
                raise VideoAnalysisError("Visual evidence is not temporally aligned with its event")
            if any(
                request.transcript[index].end_seconds < event_start
                or request.transcript[index].start_seconds > event_end
                for index in audio
            ):
                raise VideoAnalysisError("Transcript evidence is not temporally aligned with its event")
            if any(
                not event_start - 2.5 <= request.ocr_observations[index]["timestamp_seconds"] <= event_end + 2.5
                for index in ocr
            ):
                raise VideoAnalysisError("OCR evidence is not temporally aligned with its event")
            if not isinstance(context, Mapping) or not isinstance(uncertainty, str) or len(uncertainty) > MAX_TEXT_CHARS:
                raise VideoAnalysisError("Domain context or uncertainty is invalid")
            for evidence_field in (
                "selected_object_evidence_frame_indexes",
                "active_tool_evidence_frame_indexes",
                "operation_evidence_frame_indexes",
                "state_change_evidence_frame_indexes",
            ):
                refs = context.get(evidence_field, [])
                if (
                    not isinstance(refs, list) or len(refs) > 20
                    or any(type(index) is not int or index not in visual for index in refs)
                ):
                    raise VideoAnalysisError(f"{evidence_field} must cite supplied visual evidence frames")
                context = dict(context)
                context[evidence_field] = list(dict.fromkeys(refs))
            for observation_field in ("selected_object", "active_tool", "operation"):
                value = context.get(observation_field, "unknown")
                if not isinstance(value, str) or len(value) > 160:
                    raise VideoAnalysisError(f"{observation_field} must be bounded text")
            if context.get("selected_object", "unknown").strip().casefold() not in {"", "unknown", "n/a"} and not context["selected_object_evidence_frame_indexes"]:
                raise VideoAnalysisError("A selected object must cite visual evidence")
            if context.get("active_tool", "unknown").strip().casefold() not in {"", "unknown", "n/a"} and not context["active_tool_evidence_frame_indexes"]:
                raise VideoAnalysisError("An active tool must cite visual evidence")
            if context.get("operation", "unknown").strip().casefold() not in {"", "unknown", "n/a"} and not context["operation_evidence_frame_indexes"]:
                raise VideoAnalysisError("A named operation must cite visual evidence")
            ui_region_evidence = context.get("ui_region_evidence", [])
            if not isinstance(ui_region_evidence, list) or len(ui_region_evidence) > 30:
                raise VideoAnalysisError("UI region evidence must be a bounded list")
            checked_ui_regions: list[dict[str, Any]] = []
            allowed_editors = {
                "3d_viewport", "outliner", "properties", "timeline",
                "shader_editor", "geometry_node_editor", "uv_editor",
                "image_editor", "text_editor", "dope_sheet", "graph_editor",
                "unknown",
            }
            for region in ui_region_evidence:
                if not isinstance(region, Mapping):
                    raise VideoAnalysisError("Each UI region evidence item must be an object")
                editor = region.get("editor", "unknown")
                frame_refs = region.get("evidence_frame_indexes", [])
                ocr_refs = region.get("ocr_observation_indexes", [])
                anchors = region.get("visual_anchors", [])
                region_confidence = region.get("confidence", 0.0)
                region_uncertainty = region.get("uncertainty", "")
                if (
                    not isinstance(editor, str) or editor not in allowed_editors
                    or not isinstance(frame_refs, list) or not frame_refs
                    or any(type(index) is not int or index not in visual for index in frame_refs)
                    or not isinstance(ocr_refs, list) or len(ocr_refs) > 30
                    or any(type(index) is not int or index not in ocr for index in ocr_refs)
                    or not isinstance(anchors, list) or len(anchors) > 12
                    or any(not isinstance(anchor, str) or not anchor or len(anchor) > 160 for anchor in anchors)
                    or isinstance(region_confidence, bool)
                    or not isinstance(region_confidence, (int, float))
                    or not 0 <= region_confidence <= 1
                    or not isinstance(region_uncertainty, str) or len(region_uncertainty) > 500
                ):
                    raise VideoAnalysisError("UI region evidence fields or citations are invalid")
                checked_ui_regions.append({
                    "editor": editor,
                    "evidence_frame_indexes": list(dict.fromkeys(frame_refs))[:20],
                    "ocr_observation_indexes": list(dict.fromkeys(ocr_refs))[:30],
                    "visual_anchors": anchors[:12],
                    "confidence": float(region_confidence),
                    "uncertainty": region_uncertainty,
                })
            context = dict(context)
            context["ui_region_evidence"] = checked_ui_regions
            geometry_outcome = context.get("geometry_outcome")
            if geometry_outcome is not None:
                if not isinstance(geometry_outcome, Mapping):
                    raise VideoAnalysisError("Geometry outcome must be an object")
                for field in ("object_or_region", "before_observation", "after_observation", "observed_change", "uncertainty"):
                    value = geometry_outcome.get(field, "unknown")
                    if not isinstance(value, str) or len(value) > 500:
                        raise VideoAnalysisError("Geometry outcome text is invalid")
                outcome_refs = geometry_outcome.get("evidence_frame_indexes", [])
                if (
                    not isinstance(outcome_refs, list)
                    or any(type(index) is not int or index not in visual for index in outcome_refs)
                ):
                    raise VideoAnalysisError("Geometry outcome must cite event visual evidence frames")
                outcome_confidence = geometry_outcome.get("confidence", 0.0)
                if (
                    isinstance(outcome_confidence, bool)
                    or not isinstance(outcome_confidence, (int, float))
                    or not 0.0 <= outcome_confidence <= 1.0
                ):
                    raise VideoAnalysisError("Geometry outcome confidence must be between 0 and 1")
                context = dict(context)
                context["geometry_outcome"] = {
                    field: geometry_outcome.get(field, "unknown")[:500]
                    for field in ("object_or_region", "before_observation", "after_observation", "observed_change", "uncertainty")
                }
                context["geometry_outcome"]["evidence_frame_indexes"] = list(outcome_refs[:20])
                context["geometry_outcome"]["confidence"] = float(outcome_confidence)
            events.append(VideoEvent(
                float(start), float(end), str(kind), summary, tuple(visual), tuple(audio),
                dict(context), float(confidence), uncertainty, tuple(ocr),
            ))

        events.sort(key=lambda event: (event.start_seconds, event.end_seconds))
        event_records = [
            {
                "event_index": event_index,
                "start_seconds": event.start_seconds,
                "end_seconds": event.end_seconds,
                "event_type": event.event_type,
                "summary": event.summary,
                "visual_evidence": list(event.visual_evidence),
                "audio_evidence": list(event.audio_evidence),
                "ocr_evidence": list(event.ocr_evidence),
                "ocr_evidence_details": [
                    {
                        "observation_index": index,
                        **dict(request.ocr_observations[index]),
                    }
                    for index in event.ocr_evidence
                ],
                "visual_evidence_details": [
                    {
                        "frame_index": index,
                        "path": request.frames[index].path,
                        "timestamp_seconds": request.frames[index].timestamp_seconds,
                        "sampling_kind": request.frames[index].sampling_kind,
                    }
                    for index in event.visual_evidence
                ],
                "audio_evidence_details": [
                    {
                        "segment_index": index,
                        "start_seconds": request.transcript[index].start_seconds,
                        "end_seconds": request.transcript[index].end_seconds,
                        "text_excerpt": request.transcript[index].text[:256],
                    }
                    for index in event.audio_evidence
                ],
                "domain_context": dict(event.blender_context),
                "blender_context": dict(event.blender_context),
                "confidence": event.confidence,
                "uncertainty": event.uncertainty,
            }
            for event_index, event in enumerate(events)
        ]

        answer = None
        answer_status = "not_requested" if not request.user_question else "not_available"
        answer_method = getattr(self.provider, "answer", None)
        if request.user_question and callable(answer_method):
            try:
                raw_answer = answer_method(request, event_records)
            except Exception as exc:
                raise VideoAnalysisError("The configured video answer provider failed") from exc
            if raw_answer is not None:
                if not isinstance(raw_answer, Mapping):
                    raise VideoAnalysisError("Video answer provider must return an object")
                answer_text = raw_answer.get("text")
                answer_refs = raw_answer.get("event_evidence", [])
                answer_confidence = raw_answer.get("confidence")
                answer_uncertainty = raw_answer.get("uncertainty", "")
                if not isinstance(answer_text, str) or not answer_text or len(answer_text) > 4_000:
                    raise VideoAnalysisError("Video answer text is missing or too long")
                if (
                    not isinstance(answer_refs, list)
                    or any(type(index) is not int or not 0 <= index < len(event_records) for index in answer_refs)
                ):
                    raise VideoAnalysisError("Video answer references invalid event indexes")
                if (
                    isinstance(answer_confidence, bool)
                    or not isinstance(answer_confidence, (int, float))
                    or not 0 <= answer_confidence <= 1
                    or not isinstance(answer_uncertainty, str)
                    or len(answer_uncertainty) > MAX_TEXT_CHARS
                ):
                    raise VideoAnalysisError("Video answer confidence or uncertainty is invalid")
                if not answer_refs and (answer_confidence > 0.25 or not answer_uncertainty):
                    raise VideoAnalysisError("An unsupported answer must be explicitly marked uncertain")
                answer = {
                    "text": answer_text,
                    "event_evidence": answer_refs,
                    "evidence_details": [
                        {
                            "event_index": index,
                            "start_seconds": event_records[index]["start_seconds"],
                            "end_seconds": event_records[index]["end_seconds"],
                            "summary": event_records[index]["summary"],
                        }
                        for index in answer_refs
                    ],
                    "confidence": float(answer_confidence),
                    "uncertainty": answer_uncertainty,
                }
                answer_status = "completed"

        operation_graph = _build_operation_graph(event_records) if request.domain == "blender" else None
        return {
            "status": "completed",
            "analysis_performed": True,
            "domain": request.domain,
            "answer_status": answer_status,
            "answer": answer,
            "events": event_records,
            "operation_graph": operation_graph,
            "procedure_recipe": (
                _build_blender_procedure_recipe(operation_graph)
                if isinstance(operation_graph, Mapping) else None
            ),
            "teaching_module": (
                _build_blender_teaching_module(
                    _build_blender_procedure_recipe(operation_graph)
                )
                if request.domain == "blender" and isinstance(operation_graph, Mapping)
                else _build_programming_teaching_module(event_records)
                if request.domain == "programming" else None
            ),
            "blender_knowledge_records": (
                _build_blender_knowledge_records(operation_graph)
                if isinstance(operation_graph, Mapping) else []
            ),
            "knowledge_records": (
                _build_blender_knowledge_records(operation_graph)
                if request.domain == "blender" and isinstance(operation_graph, Mapping)
                else _build_video_knowledge_records(event_records, request.domain)
            ),
            "evidence_policy": "Every event is grounded in supplied frame, transcript, and/or OCR evidence indexes.",
        }

    def register(self, registry: ToolRegistry) -> None:
        """Register a workspace-scoped Blender video analysis tool."""
        registry.register(ToolSpec(
            "video.analyze_blender",
            lambda arguments: self.analyze(self.build_request(
                duration_seconds=arguments["duration_seconds"],
                frame_paths=arguments["frame_paths"],
                frame_timestamps=arguments["frame_timestamps"],
                frame_kinds=arguments.get("frame_kinds"),
                transcript=arguments.get("transcript", []),
                ocr_observations=arguments.get("ocr_observations", []),
                user_question=arguments.get("user_question", ""),
                domain="blender",
            )),
            PermissionTier.WORKSPACE,
            "Analyze authorized local Blender frames, timestamped transcript, and OCR evidence.",
            argument_types={
                "duration_seconds": float,
                "frame_paths": list,
                "frame_timestamps": list,
                "frame_kinds": list,
                "transcript": list,
                "ocr_observations": list,
                "user_question": str,
            },
            required_arguments=("duration_seconds", "frame_paths", "frame_timestamps"),
            max_argument_bytes=1_048_576,
            max_result_bytes=1_048_576,
        ))
        registry.register(ToolSpec(
            "video.compare_blender_graphs",
            lambda arguments: compare_blender_operation_graphs(
                arguments["first_graph"],
                arguments["second_graph"],
                minimum_similarity=arguments.get("minimum_similarity", 0.5),
            ),
            PermissionTier.WORKSPACE,
            "Compare two previously analyzed Blender tutorial operation graphs without retaining source videos.",
            argument_types={
                "first_graph": dict,
                "second_graph": dict,
                "minimum_similarity": float,
            },
            required_arguments=("first_graph", "second_graph"),
            max_argument_bytes=1_048_576,
            max_result_bytes=1_048_576,
        ))
