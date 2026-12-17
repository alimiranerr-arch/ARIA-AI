"""Local ComfyUI bridge for ARIA image and video generation.

ARIA supplies an API-format workflow exported from ComfyUI. The bridge submits
it to a loopback-only ComfyUI server and saves completed image/video artifacts.
It does not bundle model weights or silently send media to a remote service.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import mimetypes
from pathlib import Path
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from typing import Any


MAX_JSON_BYTES = 4 * 1024 * 1024
MAX_INPUT_IMAGE_BYTES = 20 * 1024 * 1024
MAX_OUTPUT_BYTES = 150 * 1024 * 1024
MAX_TIMEOUT_SECONDS = 60 * 60
ALLOWED_INPUT_IMAGE_TYPES = {
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
    ".webp": ("image/webp", b"RIFF"),
}
ALLOWED_OUTPUT_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".webm", ".mov"
}
_SAFE_FILENAME = re.compile(r"^[A-Za-z0-9_.-]{1,180}$")


class MediaGenerationError(RuntimeError):
    """Raised when a local media workflow cannot be completed safely."""


@dataclass(frozen=True)
class GeneratedMedia:
    path: Path
    media_type: str
    prompt_id: str
    filename: str


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req: Any, fp: Any, code: int, msg: str,
                         headers: Any, newurl: str) -> None:
        raise urllib.error.HTTPError(
            req.full_url, code, "Redirects are disabled", headers, fp
        )


def validate_comfy_endpoint(endpoint: str) -> str:
    if not isinstance(endpoint, str) or not endpoint.strip():
        raise ValueError("A local ComfyUI endpoint is required")
    from urllib.parse import urlsplit
    try:
        parsed = urlsplit(endpoint.strip())
        port = parsed.port
    except ValueError as exc:
        raise ValueError("Invalid ComfyUI endpoint") from exc
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme != "http"
        or host not in {"localhost", "127.0.0.1", "::1"}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or (port is not None and not 1 <= port <= 65535)
    ):
        raise ValueError("ComfyUI must use a plain HTTP loopback endpoint")
    authority = f"[{host}]" if ":" in host else host
    return f"http://{authority}:{port or 8188}"


class ComfyUIMediaGenerator:
    """Run user-supplied ComfyUI API workflows on the local machine.

    Image generation uses an image workflow; video generation uses a video
    workflow. Image-to-image and image-to-video are supported by supplying an
    image input node in the workflow and setting the corresponding arguments.
    """

    def __init__(
        self,
        *,
        endpoint: str = "http://127.0.0.1:8188",
        timeout_seconds: float = 900,
        poll_interval_seconds: float = 1.0,
        opener: Any = None,
    ) -> None:
        self.endpoint = validate_comfy_endpoint(endpoint)
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not 1 <= timeout_seconds <= MAX_TIMEOUT_SECONDS
        ):
            raise ValueError("timeout_seconds must be between 1 and 3600")
        if (
            isinstance(poll_interval_seconds, bool)
            or not isinstance(poll_interval_seconds, (int, float))
            or not 0.1 <= poll_interval_seconds <= 30
        ):
            raise ValueError("poll_interval_seconds must be between 0.1 and 30")
        self.timeout_seconds = float(timeout_seconds)
        self.poll_interval_seconds = float(poll_interval_seconds)
        self.opener = opener or urllib.request.build_opener(
            urllib.request.ProxyHandler({}), _NoRedirect()
        )

    def _open(self, request: urllib.request.Request, limit: int) -> bytes:
        try:
            with self.opener.open(request, timeout=min(self.timeout_seconds, 120)) as response:
                data = response.read(limit + 1)
            if len(data) > limit:
                raise MediaGenerationError("ComfyUI response exceeded the configured size limit")
            return data
        except MediaGenerationError:
            raise
        except urllib.error.HTTPError as exc:
            raise MediaGenerationError(f"ComfyUI returned HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise MediaGenerationError("Could not connect to the local ComfyUI server") from exc

    def _json_request(self, method: str, path: str, payload: dict | None = None) -> dict:
        body = None if payload is None else json.dumps(
            payload, ensure_ascii=False
        ).encode("utf-8")
        if body is not None and len(body) > MAX_JSON_BYTES:
            raise MediaGenerationError("Workflow request is too large")
        request = urllib.request.Request(
            self.endpoint + path,
            data=body,
            headers={"Content-Type": "application/json"} if body is not None else {},
            method=method,
        )
        raw = self._open(request, MAX_JSON_BYTES)
        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MediaGenerationError("ComfyUI returned invalid JSON") from exc
        if not isinstance(result, dict):
            raise MediaGenerationError("ComfyUI returned an invalid response")
        return result

    @staticmethod
    def _set_node_input(workflow: dict, node_id: str, input_name: str, value: Any) -> None:
        if not isinstance(node_id, str) or not node_id or len(node_id) > 80:
            raise ValueError("A valid workflow node ID is required")
        if not isinstance(input_name, str) or not input_name or len(input_name) > 100:
            raise ValueError("A valid workflow input name is required")
        node = workflow.get(node_id)
        if not isinstance(node, dict) or not isinstance(node.get("inputs"), dict):
            raise ValueError(f"Workflow node {node_id!r} has no inputs object")
        if input_name not in node["inputs"]:
            raise ValueError(f"Workflow input {input_name!r} does not exist on node {node_id!r}")
        node["inputs"][input_name] = value

    def _upload_image(self, image_path: str | Path) -> str:
        path = Path(image_path)
        if path.is_symlink() or not path.is_file():
            raise ValueError("Input image must be an existing regular file")
        suffix = path.suffix.lower()
        if suffix not in ALLOWED_INPUT_IMAGE_TYPES:
            raise ValueError("Input image must be PNG, JPEG, or WebP")
        if path.stat().st_size > MAX_INPUT_IMAGE_BYTES:
            raise ValueError("Input image exceeds the 20 MiB limit")
        data = path.read_bytes()
        mime, signature = ALLOWED_INPUT_IMAGE_TYPES[suffix]
        if suffix in {".jpg", ".jpeg"}:
            valid = data.startswith(signature)
        elif suffix == ".webp":
            valid = len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP"
        else:
            valid = data.startswith(signature)
        if not valid:
            raise ValueError("Input image file signature does not match its extension")

        boundary = "----ARIA" + uuid.uuid4().hex
        fields = [
            (b"image", path.name.encode("utf-8"), mime.encode("ascii"), data),
            (b"overwrite", b"false", b"text/plain", b"false"),
        ]
        chunks = []
        for name, filename, content_type, value in fields:
            chunks.extend([
                b"--" + boundary.encode("ascii") + b"\r\n",
                b'Content-Disposition: form-data; name="' + name + b'"',
            ])
            if name == b"image":
                chunks.append(b'; filename="' + filename.replace(b'"', b"") + b'"')
            chunks.extend([
                b"\r\nContent-Type: " + content_type + b"\r\n\r\n",
                value + b"\r\n",
            ])
        chunks.append(b"--" + boundary.encode("ascii") + b"--\r\n")
        request = urllib.request.Request(
            self.endpoint + "/upload/image",
            data=b"".join(chunks),
            headers={"Content-Type": "multipart/form-data; boundary=" + boundary},
            method="POST",
        )
        raw = self._open(request, 64 * 1024)
        try:
            result = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise MediaGenerationError("ComfyUI returned invalid image-upload metadata") from exc
        name = result.get("name") if isinstance(result, dict) else None
        if not isinstance(name, str) or not name or "/" in name or "\\" in name:
            raise MediaGenerationError("ComfyUI returned an invalid uploaded image name")
        subfolder = result.get("subfolder", "")
        if not isinstance(subfolder, str) or ".." in Path(subfolder).parts:
            raise MediaGenerationError("ComfyUI returned an invalid image subfolder")
        return (subfolder + "/" if subfolder else "") + name

    @staticmethod
    def _output_references(history_entry: dict) -> list[dict]:
        outputs = history_entry.get("outputs")
        if not isinstance(outputs, dict):
            return []
        found = []
        for node_output in outputs.values():
            if not isinstance(node_output, dict):
                continue
            for key in ("images", "gifs", "videos"):
                items = node_output.get(key, [])
                if not isinstance(items, list):
                    continue
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    filename = item.get("filename")
                    subfolder = item.get("subfolder", "")
                    folder_type = item.get("type", "output")
                    if (
                        isinstance(filename, str)
                        and _SAFE_FILENAME.fullmatch(filename)
                        and Path(filename).suffix.lower() in ALLOWED_OUTPUT_EXTENSIONS
                        and isinstance(subfolder, str)
                        and ".." not in Path(subfolder).parts
                        and folder_type in {"output", "temp"}
                    ):
                        found.append({
                            "filename": filename,
                            "subfolder": subfolder,
                            "type": folder_type,
                        })
        return found

    def _wait_for_history(self, prompt_id: str) -> dict:
        deadline = time.monotonic() + self.timeout_seconds
        while time.monotonic() < deadline:
            history = self._json_request(
                "GET", "/history/" + urllib.parse.quote(prompt_id, safe="")
            )
            entry = history.get(prompt_id)
            if isinstance(entry, dict):
                status = entry.get("status", {})
                if isinstance(status, dict) and status.get("status_str") == "error":
                    raise MediaGenerationError("ComfyUI workflow failed; inspect its local execution log")
                references = self._output_references(entry)
                if references:
                    return {"entry": entry, "references": references}
            time.sleep(self.poll_interval_seconds)
        raise MediaGenerationError("Timed out while waiting for the local generation workflow")

    def _download_output(self, reference: dict, output_dir: str | Path, prompt_id: str) -> GeneratedMedia:
        query = urllib.parse.urlencode(reference)
        request = urllib.request.Request(self.endpoint + "/view?" + query, method="GET")
        raw = self._open(request, MAX_OUTPUT_BYTES)
        filename = reference["filename"]
        suffix = Path(filename).suffix.lower()
        media_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        if suffix in {".mp4", ".webm", ".mov"} and not media_type.startswith("video/"):
            media_type = "video/" + suffix.lstrip(".")
        elif suffix in {".png", ".jpg", ".jpeg", ".webp", ".gif"} and not media_type.startswith("image/"):
            media_type = "image/" + suffix.lstrip(".")
        directory = Path(output_dir)
        directory.mkdir(parents=True, exist_ok=True)
        safe_prompt_id = re.sub(r"[^A-Za-z0-9_-]", "", prompt_id)[:48]
        destination = directory / f"{safe_prompt_id}_{filename}"
        if destination.exists():
            raise MediaGenerationError("Refusing to overwrite an existing generated file")
        destination.write_bytes(raw)
        return GeneratedMedia(destination, media_type, prompt_id, filename)

    def generate(
        self,
        workflow: dict,
        *,
        output_dir: str | Path,
        prompt: str | None = None,
        prompt_node_id: str | None = None,
        prompt_input_name: str = "text",
        input_image: str | Path | None = None,
        image_node_id: str | None = None,
        image_input_name: str = "image",
        media_kind: str = "image",
    ) -> list[GeneratedMedia]:
        """Run a ComfyUI API workflow and return its generated files."""
        if media_kind not in {"image", "video"}:
            raise ValueError("media_kind must be 'image' or 'video'")
        if not isinstance(workflow, dict) or not workflow or len(workflow) > 2000:
            raise ValueError("A non-empty ComfyUI API workflow is required")
        try:
            prepared = json.loads(json.dumps(workflow))
        except (TypeError, ValueError) as exc:
            raise ValueError("Workflow must contain JSON-compatible values") from exc
        if prompt is not None:
            if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 10_000:
                raise ValueError("Prompt must contain 1 to 10000 characters")
            if prompt_node_id is None:
                raise ValueError("prompt_node_id is required when prompt is provided")
            self._set_node_input(prepared, prompt_node_id, prompt_input_name, prompt)
        if input_image is not None:
            if image_node_id is None:
                raise ValueError("image_node_id is required when input_image is provided")
            uploaded_name = self._upload_image(input_image)
            self._set_node_input(prepared, image_node_id, image_input_name, uploaded_name)

        response = self._json_request("POST", "/prompt", {
            "prompt": prepared,
            "client_id": str(uuid.uuid4()),
        })
        prompt_id = response.get("prompt_id")
        if not isinstance(prompt_id, str) or not prompt_id:
            detail = json.dumps(response.get("error", response), ensure_ascii=False)[:1000]
            raise MediaGenerationError("ComfyUI rejected the workflow: " + detail)
        result = self._wait_for_history(prompt_id)
        artifacts = []
        for reference in result["references"]:
            suffix = Path(reference["filename"]).suffix.lower()
            is_video = suffix in {".mp4", ".webm", ".mov"}
            is_image = suffix in {".png", ".jpg", ".jpeg", ".webp", ".gif"}
            if (media_kind == "video" and not is_video) or (media_kind == "image" and not is_image):
                continue
            artifacts.append(self._download_output(reference, output_dir, prompt_id))
        if not artifacts:
            raise MediaGenerationError(
                f"Workflow completed but produced no supported {media_kind} output"
            )
        return artifacts

    def generate_image(self, workflow: dict, **kwargs: Any) -> list[GeneratedMedia]:
        return self.generate(workflow, media_kind="image", **kwargs)

    def generate_video(self, workflow: dict, **kwargs: Any) -> list[GeneratedMedia]:
        return self.generate(workflow, media_kind="video", **kwargs)
