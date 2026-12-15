"""Run ARIA's authored programming lessons against a local Ollama model.

Example:
  python -m training.run_lesson_session --model qwen2.5-coder:7b

This assesses in-context comprehension and persists mastered concepts as local
retrieval memory; it does not fine-tune or update model weights.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from aria.lesson_runtime import LearnerProviderError, LessonSession, OllamaLessonLearner
from aria.learning_memory import LearningMemoryStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run ARIA's programming lesson pack")
    parser.add_argument("--model", required=True, help="Installed local Ollama model name")
    parser.add_argument("--endpoint", default="http://127.0.0.1:11434",
                        help="Loopback Ollama endpoint (default: localhost)")
    parser.add_argument("--pack", default="docs/learning/foundations_stage_001.json",
                        help="Lesson pack JSON path")
    parser.add_argument("--report", default="data/learning-session-stage-001.json",
                        help="Where to save the assessment report")
    parser.add_argument("--memory", default="data/learning-memory.json",
                        help="Local durable memory file for mastered lessons")
    parser.add_argument("--pass-percent", type=int, default=80,
                        help="Minimum lesson score (default: 80)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        learner = OllamaLessonLearner(args.model, endpoint=args.endpoint)
        memory = LearningMemoryStore(args.memory)
        session = LessonSession(
            learner,
            pass_percent=args.pass_percent,
            memory_store=memory,
        )
        results = session.run_pack(args.pack, model_name=args.model)
    except (ValueError, OSError, LearnerProviderError) as exc:
        print(f"Lesson session could not complete: {exc}", file=sys.stderr)
        return 2

    report = {
        "schema_version": 1,
        "assessment_type": "in_context_comprehension_not_weight_training",
        "model_name": args.model,
        "lessons": [result.to_dict() for result in results],
        "all_lessons_passed": all(result.passed for result in results),
    }
    report_path = Path(args.report)
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    for result in results:
        state = "PASS" if result.passed else "NOT MASTERED"
        print(f"{result.language}: {result.score_percent}% — {state}")
    print(f"Assessment report: {report_path}")
    return 0 if report["all_lessons_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
