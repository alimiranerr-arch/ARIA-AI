"""Small, allowlisted JSON API client used by ARIA provider connectors."""
from __future__ import annotations

import json
import os
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen


class ConnectorError(RuntimeError):
    """A safe-to-display connector error without credentials."""


Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, bytes]]


def urllib_transport(
    url: str, method: str, headers: dict[str, str], body: bytes | None
) -> tuple[int, bytes]:
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=20) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()
    except (URLError, TimeoutError) as exc:
        raise ConnectorError("The provider could not be reached.") from exc


class JsonApiClient:
    """Calls a fixed provider host; callers can only supply relative API paths."""

    def __init__(
        self,
        base_url: str,
        token: str | None = None,
        *,
        token_env: str | None = None,
        transport: Transport = urllib_transport,
    ) -> None:
        parsed = urlsplit(base_url)
        if parsed.scheme != "https" or not parsed.netloc or parsed.path not in ("", "/"):
            raise ValueError("API base URL must be an HTTPS origin.")
        if parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("API base URL must not contain credentials or query data.")
        self.base_url = base_url.rstrip("/")
        self.token = token or (os.getenv(token_env, "") if token_env else "")
        self.transport = transport

    def request(
        self,
        path: str,
        *,
        method: str = "GET",
        params: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        approved: bool = False,
    ) -> dict[str, Any] | list[Any]:
        if not path.startswith("/") or path.startswith("//") or ".." in path.split("/"):
            raise ValueError("Only safe relative API paths are allowed.")
        method = method.upper()
        if method not in {"GET", "POST", "PATCH", "PUT", "DELETE"}:
            raise ValueError("Unsupported HTTP method.")
        if method != "GET" and not approved:
            raise PermissionError("This write action requires explicit user approval.")
        if not self.token:
            raise ConnectorError("This provider is not connected: server-side token is missing.")

        url = self.base_url + path
        if params:
            clean_params = {key: value for key, value in params.items() if value is not None}
            if clean_params:
                url += "?" + urlencode(clean_params, doseq=True)
        headers = {
            "Accept": "application/json",
            "Authorization": f"Bearer {self.token}",
            "User-Agent": "ARIA-Connectors/0.1",
        }
        payload = None
        if body is not None:
            payload = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        status, raw = self.transport(url, method, headers, payload)
        if status < 200 or status >= 300:
            # Do not include raw response or request headers: providers may echo secrets.
            if status in (401, 403):
                raise ConnectorError("The provider rejected the credentials or permissions.")
            if status == 404:
                raise ConnectorError("The requested provider resource was not found.")
            raise ConnectorError(f"The provider request failed (HTTP {status}).")
        if not raw:
            return {}
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ConnectorError("The provider returned an invalid JSON response.") from exc
        if not isinstance(parsed, (dict, list)):
            raise ConnectorError("The provider returned an unexpected response.")
        return parsed
