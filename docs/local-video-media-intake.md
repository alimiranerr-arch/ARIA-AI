# Local video media intake milestone

The `training/media_intake.py` module adds a bounded local-media stage:

- Inspects a caller-supplied video with `ffprobe`, recording duration, dimensions,
  codecs, file size, and SHA-256 provenance.
- Rejects unsupported extensions, empty/oversized files, excessive duration,
  and unreasonable dimensions.
- Extracts timestamp-spaced JPEG frames and (when present) mono 16 kHz WAV audio
  with locally installed FFmpeg.
- Checks both file size and SHA-256 content identity before extraction, and
  applies explicit frame, duration, and subprocess time limits.

## Extraction modes

- `normal` (default) runs frame extraction and audio extraction sequentially.
- `turbo` runs those two independent FFmpeg jobs concurrently with a fixed
  two-worker limit and bounded subprocess timeouts. If the source has no audio,
  only the frame job runs.

Turbo currently accelerates only this media-extraction stage. It does not
parallelize transcription or visual reasoning, does not add adaptive scene
sampling, and does not promise a 4x or any other end-to-end speedup. Actual
performance depends on storage, CPU, codecs, and whether two simultaneous
FFmpeg reads contend for resources. Benchmark on target hardware before
choosing a default.

The content hash check catches same-size file replacements that a size-only
check would miss. It is a pre-extraction integrity check, not a guarantee
against a file being modified concurrently while FFmpeg is reading it.

This is media preparation, **not video understanding**. It does not download
YouTube content, transcribe speech, interpret frames, generate lessons, execute
code, or train ARIA weights. Speech recognition and timestamp-aligned
multimodal lesson analysis remain separate milestones. Only process media that
the user owns or is authorized to use. Extracted content remains pending review
and is not automatically approved for training.

Install FFmpeg separately and run tests with:

```bash
python -m pytest tests/test_media_intake.py
```


## Frame sampling modes

- `uniform` (default) takes frames at the configured fixed interval.
- `scene` uses FFmpeg's scene-change score, always includes the opening frame,
  then keeps frames whose score exceeds `scene_threshold` (default 0.25).
  The `max_frames` cap still applies. Detected frame timestamps are returned
  in `frame_timestamps_seconds`.

Scene sampling is a visual-change heuristic, not semantic understanding. It may
miss subtle code edits, cursor movement, narration-only teaching moments, or
small changes in a Blender interface. It must be evaluated against representative
tutorials before being treated as a replacement for uniform sampling. For
instructional videos, compare both modes and retain transcript/timeline evidence.
