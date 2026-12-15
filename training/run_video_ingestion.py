"""Run review-first video ingestion on an authorized local video file.

This CLI never downloads YouTube/media URLs. The caller must supply a local
file and affirm they have permission to process it. Outputs remain pending
human review and are not model training.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from training.local_video_providers import (
    FasterWhisperSpeechProvider,
    OllamaVisionProvider,
)
from training.video_ingestion_pipeline import process_authorized_local_video


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, help="Path to an authorized local video file")
    parser.add_argument("--authorized", action="store_true",
                        help="Confirm you have permission to process this local media")
    parser.add_argument("--source-id", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--source-url", required=True, help="Original HTTPS source URL (metadata only)")
    parser.add_argument("--license-name", required=True)
    parser.add_argument("--license-url")
    parser.add_argument("--language", required=True, help="Whisper language code, e.g. en or tr")
    parser.add_argument("--duration-seconds", required=True, type=float)
    parser.add_argument("--output", required=True, help="New JSON report path; existing files are not overwritten")
    parser.add_argument("--frames-dir", required=True, help="Directory for extracted JPEG frames")
    parser.add_argument("--whisper-model", required=True,
                        help="Path to an existing local CTranslate2 model directory containing model.bin")
    parser.add_argument("--ollama-model", required=True,
                        help="Already-installed local vision model name in Ollama")
    parser.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    parser.add_argument("--compute-type", choices=("int8", "int8_float16", "float16", "float32"),
                        default="int8")
    parser.add_argument("--interval-seconds", type=float, default=5.0)
    parser.add_argument("--max-frames", type=int, default=12)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.authorized:
        parser.error("explicit --authorized confirmation is required")
    video = Path(args.video)
    output = Path(args.output)
    if output.exists() or output.is_symlink():
        parser.error("output path already exists; refusing to overwrite")
    if not video.is_file() or video.is_symlink():
        parser.error("--video must point to an existing regular local file")
    try:
        speech = FasterWhisperSpeechProvider(
            args.whisper_model, device=args.device, compute_type=args.compute_type
        )
        vision = OllamaVisionProvider(args.ollama_model)
        records, frames = process_authorized_local_video(
            video,
            source_id=args.source_id,
            title=args.title,
            source_url=args.source_url,
            license_name=args.license_name,
            license_url=args.license_url,
            language=args.language,
            speech_provider=speech,
            vision_provider=vision,
            frame_output_dir=args.frames_dir,
            duration_seconds=args.duration_seconds,
            interval_seconds=args.interval_seconds,
            max_frames=args.max_frames,
        )
        report = {
            "report_version": 1,
            "status": "pending_human_review",
            "training_performed": False,
            "source": {
                "id": args.source_id,
                "title": args.title,
                "url": args.source_url,
                "license_name": args.license_name,
                "license_url": args.license_url,
                "local_file_name": video.name,
            },
            "processing": {
                "speech_provider": f"{speech.name}:{speech.version}",
                "vision_provider": f"{vision.name}:{vision.version}",
                "record_count": len(records),
                "audio_record_count": sum(r.source_type == "audio" for r in records),
                "visual_record_count": sum(r.source_type == "video" for r in records),
                "frame_count": len(frames),
            },
            "records": [record.to_dict() for record in records],
            "frames": [
                {"timestamp_ms": frame.timestamp_ms, "path": frame.path,
                 "size_bytes": frame.size_bytes, "sha256": frame.sha256}
                for frame in frames
            ],
        }
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(2, f"ARIA video ingestion failed: {exc}\n")
    print(f"Created pending-review report: {output}")
    print(f"Records: {len(records)} | frames: {len(frames)} | model training: NO")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
