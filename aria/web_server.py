"""Minimal standard-library web host for the ARIA preview.

This serves the static web shell and exposes a non-sensitive health endpoint.
It deliberately does not pretend an AI inference backend is connected.
"""
from __future__ import annotations

import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEB_ROOT = (PROJECT_ROOT / "web").resolve()


class AriaRequestHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(WEB_ROOT), **kwargs)

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/health":
            payload = {
                "service": "aria-web",
                "status": "ok",
                "ai_ready": False,
                "message": "Web katmanı çalışıyor; yapay zekâ motoru henüz bağlanmadı.",
            }
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/":
            self.path = "/index.html"
        super().do_GET()

    def log_message(self, format: str, *args) -> None:
        # Keep local development output concise; production logging is separate.
        super().log_message(format, *args)


def main() -> None:
    host = "127.0.0.1"
    port = 8000
    server = ThreadingHTTPServer((host, port), AriaRequestHandler)
    print(f"ARIA web preview: http://{host}:{port}")
    print(f"Health endpoint: http://{host}:{port}/api/health")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nARIA web preview stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
