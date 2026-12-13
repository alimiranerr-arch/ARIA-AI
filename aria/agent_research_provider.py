"""Optional Brave Search API adapter for bounded, source-linked research.

Network access is opt-in and requires BRAVE_SEARCH_API_KEY. Requests are sent
only to Brave's fixed HTTPS API endpoint; result pages are not fetched here.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
import urllib.error
import urllib.parse
import urllib.request
from typing import Any
from urllib.parse import urlsplit

ENDPOINT = "https://api.search.brave.com/res/v1/web/search"
MAX_RESPONSE_BYTES = 1_000_000
MAX_QUERY_CHARS = 600


class ResearchProviderError(RuntimeError):
    """Search provider is unavailable or returned an invalid response."""


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


@dataclass(frozen=True)
class SearchHit:
    title: str
    url: str
    description: str
    publisher: str = ""
    fetched_at: str | None = None


class BraveWebSearchProvider:
    """Small standard-library client; never scrapes result pages."""

    def __init__(self, api_key: str, *, timeout_seconds: float = 8.0) -> None:
        if not isinstance(api_key, str) or not api_key.strip() or len(api_key) > 512:
            raise ValueError("A valid Brave Search API key is required")
        if (
            isinstance(timeout_seconds, bool)
            or not isinstance(timeout_seconds, (int, float))
            or not math.isfinite(float(timeout_seconds))
            or not 1 <= float(timeout_seconds) <= 20
        ):
            raise ValueError("timeout_seconds must be between 1 and 20")
        self._api_key = api_key.strip()
        self._timeout = float(timeout_seconds)
        self._opener = urllib.request.build_opener(_NoRedirect())

    @staticmethod
    def _safe_result_url(value: Any) -> str | None:
        if not isinstance(value, str) or len(value) > 2048:
            return None
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            return None
        if parsed.username is not None or parsed.password is not None:
            return None
        return value

    def search(self, query: str, *, count: int = 8, search_lang: str = 'tr') -> list[SearchHit]:
        if not isinstance(query, str) or not query.strip() or len(query) > MAX_QUERY_CHARS:
            raise ValueError("query must contain 1 to 600 characters")
        if type(count) is not int or not 1 <= count <= 10:
            raise ValueError("count must be between 1 and 10")
        if search_lang not in ("tr", "en"):
            raise ValueError("search_lang must be tr or en")

        params = urllib.parse.urlencode({
            "q": query.strip(),
            "count": count,
            "safesearch": "strict",
            "country": "ALL",
            "search_lang": search_lang,
            "text_decorations": "false",
            "extra_snippets": "false",
            "result_filter": "web",
        })
        request = urllib.request.Request(
            ENDPOINT + "?" + params,
            headers={
                "Accept": "application/json",
                "X-Subscription-Token": self._api_key,
                "User-Agent": "ARIA-Research/0.1",
            },
            method="GET",
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                if response.status != 200:
                    raise ResearchProviderError(
                        f"Search provider returned HTTP {response.status}"
                    )
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as exc:
            # Never include response bodies or request headers; they may contain secrets.
            raise ResearchProviderError(
                f"Search provider returned HTTP {exc.code}"
            ) from None
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ResearchProviderError(
                f"Search provider connection failed: {type(exc).__name__}"
            ) from None

        if len(raw) > MAX_RESPONSE_BYTES:
            raise ResearchProviderError("Search provider response exceeded the size limit")
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ResearchProviderError("Search provider returned invalid JSON") from None
        if not isinstance(payload, dict):
            raise ResearchProviderError("Search provider returned an invalid response shape")

        web = payload.get("web")
        results = web.get("results") if isinstance(web, dict) else None
        if not isinstance(results, list):
            raise ResearchProviderError("Search provider response has no web results")

        hits: list[SearchHit] = []
        for item in results[:count]:
            if not isinstance(item, dict):
                continue
            title = item.get("title")
            url = self._safe_result_url(item.get("url"))
            description = item.get("description") or ""
            if not isinstance(title, str) or not title.strip() or not url:
                continue
            if not isinstance(description, str):
                description = ""
            publisher = ""
            meta = item.get("meta_url")
            if isinstance(meta, dict) and isinstance(meta.get("hostname"), str):
                publisher = meta["hostname"][:300]
            fetched_at = None
            fetched_epoch = item.get("fetched_content_timestamp")
            if isinstance(fetched_epoch, (int, float)) and not isinstance(fetched_epoch, bool):
                if math.isfinite(float(fetched_epoch)) and 0 <= fetched_epoch <= 4_102_444_800:
                    fetched_at = datetime.fromtimestamp(
                        fetched_epoch, tz=timezone.utc
                    ).isoformat()
            hits.append(SearchHit(
                title=title.strip()[:500],
                url=url,
                description=description[:8000],
                publisher=publisher,
                fetched_at=fetched_at,
            ))
        return hits
