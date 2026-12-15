# Local video inference providers

ARIA now has optional concrete local inference adapters in
`training/local_video_providers.py`:

- `FasterWhisperSpeechProvider` runs speech recognition through
  `faster-whisper`. Install the package separately and point it at a model
  already available locally. It returns timestamped text segments.
- `OllamaVisionProvider` sends sampled frame images to a vision-capable Ollama
  model through loopback HTTP only (127.0.0.1, localhost, or ::1). It disables
  proxy use, bounds image/response sizes and request timeouts, and asks the
  model to describe visible content only.

## Setup

1. Install FFmpeg and ensure `ffmpeg` is on PATH.
2. Install the optional STT dependency in the ARIA environment:
   `python -m pip install faster-whisper`.
3. Install and start Ollama locally, then obtain a vision-capable model using
   Ollama's own model-management workflow.
4. Create the providers and pass them to
   `process_authorized_local_video(...)` in
   `training/video_ingestion_pipeline.py`.

Example:

```python
from training.local_video_providers import (
    FasterWhisperSpeechProvider,
    OllamaVisionProvider,
)
from training.video_ingestion_pipeline import process_authorized_local_video

speech = FasterWhisperSpeechProvider("small", device="cpu", compute_type="int8")
vision = OllamaVisionProvider("llava")
records, frames = process_authorized_local_video(
    "authorized-lesson.mp4",
    source_id="lesson-001",
    title="Authorized lesson",
    source_url="https://example.org/lesson",
    license_name="Permission confirmed",
    license_url=None,
    language="en",
    speech_provider=speech,
    vision_provider=vision,
    frame_output_dir="data/video-frames/lesson-001",
    duration_seconds=120,
)
```

The example is illustrative: the local model name must exist on the machine,
the source must be legally available for processing, and FFmpeg must be
installed. Model downloads are not performed by ARIA. All resulting learning
records remain pending review and are not automatically approved for training.
These adapters perform inference, not model-weight training. A local run is
required before claiming end-to-end video ingestion works on a particular PC.
