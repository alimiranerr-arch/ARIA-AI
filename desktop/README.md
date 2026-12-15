# ARIA Desktop 0.2.0

ARIA Desktop is a Windows x64 desktop client shell with a Turkish-first interface.

## Windows installer

The GitHub Actions workflow builds the desktop application and packages it with
Inno Setup into `ARIA-Setup-x64.exe`. The setup wizard is Turkish/English and
supports choosing the install folder, creating a Start Menu shortcut, optionally
creating a desktop shortcut, and uninstalling ARIA through Windows Settings.

The installer is generated from `desktop/installer/aria-setup.iss`. The CI
artifact is named `ARIA-Windows-Setup-x64`.

## Important server status

The desktop client is not yet connected to a production ARIA backend. It reads
`ARIA_API_BASE_URL` when launched, but the chat API client and server-side
services are not implemented. Do not enter credentials or sensitive data into
this prototype. No messages or selected files are uploaded.

The production design is server-centred: the Windows app will be a client, while
the model runtime, learning pipeline, file/video processing, and account services
will run on the chosen ARIA server. The server address and API contract must be
confirmed before enabling network traffic.

## Development

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r desktop/requirements.txt
python -m desktop.aria_desktop.main
```

## Local executable build

```powershell
python -m pip install -r desktop/requirements.txt
pyinstaller --noconfirm --clean --windowed --name ARIA --paths . --paths desktop --add-data "docs/learning/foundations_stage_001.json;docs/learning" desktop/aria_desktop/main.py
```

The Windows Actions workflow additionally runs Inno Setup to produce the
installable setup wizard. The prototype is unsigned; Windows SmartScreen may
show a publisher warning until a code-signing certificate is available.

## Local programming lesson sessions

The desktop now includes a **Programlama öğrenimi** page. It uses an Ollama
instance bound to loopback only (`http://127.0.0.1:11434`) and sends the
authored Python and JavaScript foundation lessons to the selected local model.
Install and start Ollama separately, then pull a coding-capable model, for
example:

```powershell
ollama pull qwen2.5-coder:7b
```

Open ARIA Desktop, choose **Öğrenme**, confirm the model name, and start the
session. A JSON assessment report is written to
`data/learning-session-stage-001.json`.

This is an in-context comprehension assessment, not fine-tuning: it does not
change model weights or prove durable knowledge after the session. Video
tutorial ingestion and the full eight-video stage gate remain separate and
incomplete. The desktop worker runs the session off the UI thread so the
window remains responsive.

Mastered lesson knowledge is retained locally in
`learning-memory.json` beside the assessment report. Only lessons scoring at
least 80% are added; later sessions pass previously mastered concepts back to
the local model as retrieval context. This is durable external knowledge
memory, not a change to the model's weights.
