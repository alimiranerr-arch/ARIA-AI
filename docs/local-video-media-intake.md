# Local video media intake milestone

The new `training/media_intake.py` module adds a bounded local-media stage:

- Inspects a caller-supplied video with `ffprobe`, recording duration, dimensions,
  codecs, file size, and SHA-256 provenance.
- Rejects unsupported extensions, empty/oversized files, excessive duration,
  and unreasonable dimensions.
- Extracts timestamp-spaced JPEG frames and (when present) mono 16 kHz WAV audio
  with locally installed FFmpeg.
- Rechecks the source file size before extraction and applies explicit frame,
  duration, and subprocess time limits.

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
