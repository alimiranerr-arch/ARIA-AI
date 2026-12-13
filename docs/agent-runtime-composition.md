# Local Agent Mode runtime composition

`aria/agent_runtime.py` provides `create_local_agent_runtime(...)` as the
application composition root for the current Agent Mode foundations.

It creates an `AgentKernel` and `AgentRunner`, then optionally wires:

- A local video pipeline when `vision_model` names an Ollama vision model that
  is already installed on the same machine.
- Local speech recognition when `speech_model_directory` points to an existing
  Faster-Whisper model directory.
- Tesseract OCR when `enable_ocr=True` and the executable/language packs are
  separately installed.

Example:

```python
from aria.agent_runtime import create_local_agent_runtime

runtime = create_local_agent_runtime(
    workspace="./aria_workspace",
    planner=my_planner_provider,
    vision_model="my-installed-vision-model",  # optional
    speech_model_directory="./models/whisper-small",  # optional
    enable_ocr=False,
)

runner = runtime.runner
```

The workspace must already exist. Model directories must already exist.
The factory does not download models, install dependencies, start Ollama,
capture microphone audio, create a UI, or grant external permissions. If no
vision model is configured, video tools are not registered. If no speech model
is configured, voice input is not registered. The frontend must record audio
as a supported workspace-relative mono PCM WAV, display the transcript, and
obtain user confirmation before passing `confirm_transcript=True` to
`run_voice_input`.

This composition root is an integration seam for an application; it is not a
finished desktop/mobile app, and it does not mean videos have been analyzed or
model weights have been trained. External actions still require the existing
trusted approval path.


## Optional local Ollama planner

If Ollama is already running on loopback and the planner model is already
installed, the convenience factory can create the planner adapter as well:

```python
from aria.agent_runtime import create_local_ollama_agent_runtime

runtime = create_local_ollama_agent_runtime(
    workspace="./aria_workspace",
    planner_model="my-installed-planner",
    vision_model="my-installed-vision-model",  # optional
    speech_model_directory="./models/whisper-small",  # optional
)
```

Planner and vision model names may refer to separately installed models. The
helper does not download models, start Ollama, or make a remote connection.
