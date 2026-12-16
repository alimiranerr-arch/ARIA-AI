"""Analyze a user-authorized local video with ARIA Luna's hosted pipeline.

Requires ffmpeg and ffprobe on PATH. Video/audio stays local during extraction;
short audio segments and up to four sampled JPEG frames are sent to the API.
The remote worker returns a lesson and does not store the media.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path


AUDIO_SEGMENT_SECONDS = 120
MAX_API_AUDIO_BASE64 = 1_200_000
MAX_LESSON_VTT_CHARS = 45_000


def post_json(api_url: str, token: str, route: str, payload: dict, timeout: int = 180) -> dict:
    encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        api_url.rstrip("/") + route,
        data=encoded,
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json; charset=utf-8",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"ARIA API returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Could not reach the ARIA API: {exc.reason}") from exc


def run_capture(args: list[str]) -> str:
    result = subprocess.run(args, check=True, capture_output=True, text=True)
    return result.stdout.strip()


def seconds_timestamp(value: float) -> str:
    millis = max(0, round(value * 1000))
    hours, millis = divmod(millis, 3_600_000)
    minutes, millis = divmod(millis, 60_000)
    seconds, millis = divmod(millis, 1_000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{millis:03d}"


def timestamp_seconds(value: str) -> float:
    parts = value.strip().replace(",", ".").split(":")
    if len(parts) == 2:
        hours, minutes, seconds = 0, int(parts[0]), float(parts[1])
    elif len(parts) == 3:
        hours, minutes, seconds = int(parts[0]), int(parts[1]), float(parts[2])
    else:
        raise ValueError(f"Unsupported VTT timestamp: {value}")
    return hours * 3600 + minutes * 60 + seconds


def cues_from_vtt(vtt: str, offset: float) -> list[dict[str, str]]:
    cues = []
    for block in re.split(r"\n\s*\n", vtt.replace("\r", "")):
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        time_line = next((line for line in lines if "-->" in line), None)
        if not time_line:
            continue
        start_text, end_text = [part.strip().split()[0] for part in time_line.split("-->")]
        text_index = lines.index(time_line) + 1
        text = re.sub(r"<[^>]*>", "", " ".join(lines[text_index:])).strip()
        if not text:
            continue
        start = timestamp_seconds(start_text) + offset
        end = timestamp_seconds(end_text) + offset
        cues.append({"start": seconds_timestamp(start), "end": seconds_timestamp(end), "text": text})
    return cues


def vtt_from_cues(cues: list[dict[str, str]]) -> str:
    blocks = ["WEBVTT"]
    for cue in cues:
        blocks.append(
            cue["start"] + " --> " + cue["end"] + "\n" + cue["text"]
        )
    return "\n\n".join(blocks) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", type=Path, required=True, help="Local video file; no URL downloading.")
    parser.add_argument("--rights-basis", choices=("owned", "licensed", "authorized"), required=True)
    parser.add_argument("--title", help="Optional lesson title.")
    parser.add_argument("--frame-count", type=int, choices=range(1, 5), default=4)
    parser.add_argument("--save-vtt", type=Path, help="Optional local path for the generated captions.")
    parser.add_argument("--save-lesson", type=Path, help="Optional local path for the lesson JSON.")
    args = parser.parse_args()

    api_url = os.environ.get("ARIA_API_URL", "").strip()
    token = os.environ.get("ARIA_API_TOKEN", "").strip()
    if not api_url.startswith("https://") or not token:
        parser.error("Set ARIA_API_URL (HTTPS) and ARIA_API_TOKEN in the environment.")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        parser.error("Install FFmpeg and ensure ffmpeg and ffprobe are on PATH.")
    try:
        video = args.video.resolve(strict=True)
    except FileNotFoundError:
        parser.error(f"Video file not found: {args.video}")
    if not video.is_file():
        parser.error("--video must point to a local file.")

    try:
        duration = float(run_capture([
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(video),
        ]))
    except (ValueError, subprocess.CalledProcessError) as exc:
        parser.error(f"Could not read video duration: {exc}")
    if not 0 < duration <= 3_600:
        parser.error("Choose a clip between 0 and 60 minutes for this free-tier prototype.")

    title = args.title or video.stem
    digest = hashlib.sha256()
    with video.open("rb") as source_file:
        for block in iter(lambda: source_file.read(1024 * 1024), b""):
            digest.update(block)
    source_id = "video-" + digest.hexdigest()[:24]
    all_cues: list[dict[str, str]] = []
    with tempfile.TemporaryDirectory(prefix="aria-luna-video-") as temp_name:
        temp = Path(temp_name)
        audio_pattern = str(temp / "audio_%04d.mp3")
        audio_stream = run_capture([
            "ffprobe", "-v", "error", "-select_streams", "a:0",
            "-show_entries", "stream=index", "-of", "csv=p=0", str(video),
        ])
        if audio_stream:
            subprocess.run([
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(video), "-vn", "-ac", "1", "-ar", "16000",
                "-c:a", "libmp3lame", "-b:a", "48k", "-f", "segment",
                "-segment_time", str(AUDIO_SEGMENT_SECONDS), "-reset_timestamps", "1",
                audio_pattern,
            ], check=True, capture_output=True)

        audio_parts = sorted(temp.glob("audio_*.mp3"))
        if not audio_parts:
            print("No audio track found; continuing with sampled images only.", file=sys.stderr)
        for index, audio_path in enumerate(audio_parts):
            raw = audio_path.read_bytes()
            encoded = base64.b64encode(raw).decode("ascii")
            if len(encoded) > MAX_API_AUDIO_BASE64:
                raise RuntimeError(
                    f"Audio chunk {index + 1} is too large for the free prototype endpoint."
                )
            result = post_json(api_url, token, "/api/video/transcribe", {
                "rights_basis": args.rights_basis,
                "audio_base64": encoded,
            })
            offset = index * AUDIO_SEGMENT_SECONDS
            cues = cues_from_vtt(result.get("vtt", ""), offset)
            if not cues and result.get("transcript"):
                # Fallback keeps the chunk's position but does not invent word timings.
                cues = [{
                    "start": seconds_timestamp(offset),
                    "end": seconds_timestamp(min(offset + AUDIO_SEGMENT_SECONDS, duration)),
                    "text": str(result["transcript"]).strip(),
                }]
            all_cues.extend(cues)
            print(f"Transcribed audio segment {index + 1}/{len(audio_parts)}")

        frames = []
        for index in range(args.frame_count):
            moment = duration * (index + 0.5) / args.frame_count
            image = temp / f"frame_{index:02d}.jpg"
            subprocess.run([
                "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                "-ss", f"{moment:.3f}", "-i", str(video),
                "-frames:v", "1", "-vf", "scale=640:-2",
                "-q:v", "7", str(image),
            ], check=True, capture_output=True)
            encoded_image = base64.b64encode(image.read_bytes()).decode("ascii")
            frames.append({
                "timestamp": seconds_timestamp(moment),
                "data_uri": "data:image/jpeg;base64," + encoded_image,
            })

        vtt = vtt_from_cues(all_cues)
        if len(vtt) > MAX_LESSON_VTT_CHARS:
            raise RuntimeError(
                "Transcript exceeds the lesson endpoint's 45,000-character limit. "
                "Analyze a shorter clip."
            )
        payload = {
            "rights_basis": args.rights_basis,
            "title": title,
            "vtt": vtt if all_cues else "",
            "frames": frames,
        }
        lesson = post_json(api_url, token, "/api/video/lesson", payload, timeout=240)

    if args.save_vtt:
        args.save_vtt.parent.mkdir(parents=True, exist_ok=True)
        args.save_vtt.write_text(vtt_from_cues(all_cues), encoding="utf-8")
    lesson["source_id"] = source_id
    lesson["title"] = title
    lesson["note"] = ""  # Add a short, edited summary here after human review.
    lesson["review_status"] = "pending"
    lesson["approved_for_rag"] = False
    lesson["human_reviewed"] = False
    lesson["rights_basis"] = args.rights_basis
    if args.save_lesson:
        args.save_lesson.parent.mkdir(parents=True, exist_ok=True)
        args.save_lesson.write_text(
            json.dumps(lesson, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(lesson, ensure_ascii=False, indent=2))
    print(
        "\nAnalysis used speech transcription and "
        f"{len(frames)} sampled frames from {video.name}. "
        "It did not continuously watch the video or train model weights."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
