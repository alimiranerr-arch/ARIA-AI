"""Convert user-provided SRT/VTT captions into timestamped, review-only JSONL.

This utility does not download videos, bypass platform controls, or train a model.
Only ingest captions the user is allowed to use. Every output record remains
unapproved for training until a separate rights and quality review is completed.
"""
import argparse
import json
import re
from pathlib import Path

TIMESTAMP = re.compile(
    r"(?P<start>\d{2}:\d{2}:\d{2}[,.]\d{3})\s+-->\s+"
    r"(?P<end>\d{2}:\d{2}:\d{2}[,.]\d{3})"
)


def _milliseconds(value: str) -> int:
    hours, minutes, rest = value.replace(",", ".").split(":")
    seconds, millis = rest.split(".")
    return ((int(hours) * 60 + int(minutes)) * 60 + int(seconds)) * 1000 + int(millis)


def parse_captions(text: str) -> list[dict]:
    """Parse common SRT/VTT cue blocks while retaining timestamps."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = normalized.split("\n")
    cues = []
    index = 0
    while index < len(lines):
        match = TIMESTAMP.search(lines[index])
        if not match:
            index += 1
            continue
        start = _milliseconds(match.group("start"))
        end = _milliseconds(match.group("end"))
        if end < start:
            raise ValueError(f"Caption end precedes start at line {index + 1}")
        index += 1
        body = []
        while index < len(lines) and lines[index].strip():
            line = lines[index].strip()
            if not line.startswith(("NOTE ", "STYLE", "REGION")):
                line = re.sub(r"<[^>]+>", "", line)
                line = re.sub(r"\\{[^}]+\\}", "", line)
                if line and line != "-->":
                    body.append(line)
            index += 1
        caption = " ".join(body).strip()
        if caption:
            cues.append({"start_ms": start, "end_ms": end, "text": caption})
    return cues


def ingest_caption_file(
    input_path: Path, output_path: Path, source_id: str, source_url: str,
    language: str, max_chars: int = 1200,
) -> int:
    if max_chars < 100:
        raise ValueError("max_chars must be at least 100")
    if not source_id.strip() or not source_url.startswith("https://"):
        raise ValueError("source_id and an HTTPS source_url are required")
    cues = parse_captions(input_path.read_text(encoding="utf-8-sig"))
    if not cues:
        raise ValueError("No timestamped captions found")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with output_path.open("w", encoding="utf-8") as stream:
        chunk = []
        chunk_start = None
        chunk_end = None
        for cue in cues:
            if chunk and sum(len(item["text"]) + 1 for item in chunk) + len(cue["text"]) > max_chars:
                _write_record(stream, source_id, source_url, language, chunk_start, chunk_end, chunk)
                count += 1
                chunk, chunk_start, chunk_end = [], None, None
            if chunk_start is None:
                chunk_start = cue["start_ms"]
            chunk_end = cue["end_ms"]
            chunk.append(cue)
        if chunk:
            _write_record(stream, source_id, source_url, language, chunk_start, chunk_end, chunk)
            count += 1
    return count


def _write_record(stream, source_id, source_url, language, start, end, cues):
    record = {
        "source_id": source_id,
        "source_url": source_url,
        "language": language,
        "start_ms": start,
        "end_ms": end,
        "text": " ".join(cue["text"] for cue in cues),
        "cues": cues,
        "review_status": "pending",
        "approved_for_training": False,
    }
    stream.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="SRT/VTT file you may use")
    parser.add_argument("--output", type=Path, required=True, help="Output JSONL path")
    parser.add_argument("--source-id", required=True, help="ID from the source catalog")
    parser.add_argument("--source-url", required=True, help="Original source URL")
    parser.add_argument("--language", required=True, help="Caption language, e.g. en or tr")
    parser.add_argument("--max-chars", type=int, default=1200)
    args = parser.parse_args()
    count = ingest_caption_file(
        args.input, args.output, args.source_id, args.source_url,
        args.language, args.max_chars,
    )
    print(f"Created {count} timestamped review record(s): {args.output}")
    print("Training approval remains false; review rights and content quality first.")


if __name__ == "__main__":
    main()
