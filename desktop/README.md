# ARIA Desktop — first usable local client

This is the first usable Windows-friendly desktop chat client for ARIA. It uses Python's built-in Tkinter UI and the local Ollama HTTP API.

## Requirements

- Windows 10/11 (also works on platforms with Python Tk support)
- Python 3.10+
- Ollama installed and running on this computer
- At least one chat model already installed in Ollama

No Python packages are required for the desktop client itself.

## Start

From the repository root:

\`\`\`powershell
python desktop/aria_desktop/main.py
\`\`\`

Or double-click \`run_aria.bat\`.

The client connects to \`http://127.0.0.1:11434\` by default. Set \`ARIA_OLLAMA_URL\` only if Ollama uses another loopback port, for example:

\`\`\`powershell
$env:ARIA_OLLAMA_URL = "http://127.0.0.1:11435"
python desktop/aria_desktop/main.py
\`\`\`

The endpoint is deliberately restricted to localhost/loopback. Remote hosts, HTTPS URLs, redirects, and proxy use are rejected/disabled.

## Privacy and current limits

- Chat turns are held in memory only and discarded when the app closes or the chat is cleared.
- This client does not upload chat content to ARIA's project servers or any cloud service.
- Ollama must already be installed and a model must already be present; this client does not download models.
- This is a local model client, not yet the trained original ARIA model. The selected Ollama model generates the answers.
- Voice, accounts, sync, Agent Mode actions, and video learning are not connected to this first client.
- Long model responses are currently returned as one completed response, not token-streamed.

## Troubleshooting

1. Start Ollama.
2. Confirm a model is installed in Ollama.
3. Click **Modelleri yenile** in ARIA.
4. Select a model and send a message.

If Windows Python reports that Tkinter is unavailable, install a Python distribution that includes Tcl/Tk.
