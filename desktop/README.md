# ARIA Desktop 0.1.0

The first Windows desktop shell for ARIA. It currently provides a dark Turkish UI,
navigation, local file selection, and explicit feature-status messaging.

**Important:** This is a UI foundation, not a functioning AI assistant yet. The
chat core, image understanding, PDF parsing UI, speech recognition, and video
understanding are not connected. The app does not upload selected files.

## Run locally

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r desktop/requirements.txt
python -m desktop.aria_desktop.main
```

## Build a Windows executable

From the repository root:

```powershell
python -m pip install -r desktop/requirements.txt
pyinstaller --noconfirm --clean --windowed --name ARIA --paths desktop desktop/aria_desktop/main.py
```

Output: `dist/ARIA/ARIA.exe` (one-folder build; avoids a slow and fragile first
one-file startup). The Windows GitHub Actions workflow publishes this folder as
a ZIP artifact. No signing certificate is included in this prototype.
