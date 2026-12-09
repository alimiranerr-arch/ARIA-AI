import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer

from aria.web_server import AriaRequestHandler


def run_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), AriaRequestHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def test_health_endpoint_reports_web_only_status():
    server = run_server()
    try:
        url = f"http://127.0.0.1:{server.server_port}/api/health"
        with urllib.request.urlopen(url, timeout=3) as response:
            payload = json.loads(response.read().decode("utf-8"))
            assert response.status == 200
            assert payload["service"] == "aria-web"
            assert payload["status"] == "ok"
            assert payload["ai_ready"] is False
    finally:
        server.shutdown()
        server.server_close()


def test_root_serves_aria_homepage():
    server = run_server()
    try:
        url = f"http://127.0.0.1:{server.server_port}/"
        with urllib.request.urlopen(url, timeout=3) as response:
            page = response.read().decode("utf-8")
            assert response.status == 200
            assert "ARIA" in page
            assert "Fikirlerin" in page
    finally:
        server.shutdown()
        server.server_close()
