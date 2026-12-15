# ARIA Desktop — local video learning

The **Video öğrenimi** page runs the authorized local-media pipeline. It does
not download YouTube videos or send media to a remote inference service.

## Optional components

The base desktop installer intentionally does not bundle the speech model
runtime or a video decoder. Install these separately when you want to use the
feature:

1. Install FFmpeg and make sure `ffmpeg` is available on PATH.
2. In the ARIA Python environment, install the optional dependency:

   ```powershell
   python -m pip install -r desktop/requirements-video.txt
   ```

3. Install Ollama and pull a vision-capable model locally (for example, a
   model that supports image input). Keep its API bound to loopback.
4. Prepare a local CTranslate2 faster-whisper model directory containing
   `model.bin` and enter that directory path in ARIA. Model aliases such as
   `small` are rejected to prevent silent network downloads.

## Using the page

1. Open **Video öğrenimi** and choose a local video file.
2. Enter its source identity, title, original HTTPS URL, rights/permission
   description, language code, and duration.
3. Confirm that you have permission to process the media.
4. Enter the locally installed Whisper and Ollama vision model names.
5. Start processing.

The pipeline extracts timestamped speech segments and a bounded set of video
frames, then writes a JSON report under the user's ARIA application-data
folder. Every record remains `pending`, `approved_for_training=false`, and
`upstream_sources_reviewed=false`. The report is not a model-training event.
Human review and later alignment/evaluation are separate steps.

## Human review and alignment export

1. In **İnsan incelemesi**, open the JSON report created by a local run.
2. Inspect each transcript or frame description individually.
3. Enter the reviewer identity and a decision rationale.
4. Approve only when both source usage rights and content accuracy have been
   independently checked; otherwise reject the record.
5. After all records have a decision, use **Onaylı kayıtları zaman eşleştir**
   to export a separate alignment JSON artifact.

Rejected records are excluded from alignment. The export requires approved
audio and/or visual records to have complete review audits and matching source
identities. Its state is aligned_pending_learning_validation; it is not yet a
curriculum completion, a mastery pass, or model training. No model weights are
modified by review or alignment export.

## Limits and current status

- Local video input only; no YouTube downloader is included.
- Video duration is limited to 10 minutes per run.
- Frame extraction is bounded by the pipeline's frame limit.
- Audio recognition and image understanding require the local optional
  dependencies and already-installed local models.
- The UI tests validate form/consent behavior, not actual inference. A real
  end-to-end run still needs a permitted sample video and working local models.
