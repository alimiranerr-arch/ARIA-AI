"""Allowlisted, read-only browser navigation for Agent Mode.

A trusted application injects a Playwright synchronous Page object and an
explicit host allowlist. Page text and links are untrusted data. This adapter
does not click controls, submit forms, download files, or access credentials.
"""
from __future__ import annotations

import ipaddress
from typing import Any, Mapping
from urllib.parse import urlsplit

from aria.agent_kernel import PermissionTier, ToolRegistry, ToolSpec


MAX_PAGE_TEXT_CHARS = 20_000
MAX_LINKS = 100


class BrowserAccessError(PermissionError):
    """Raised when a browser request is outside the trusted host policy."""


class BrowserTools:
    """Expose bounded read-only navigation through an injected browser page."""

    def __init__(self, page: Any, *, allowed_hosts: tuple[str, ...], timeout_ms: int = 15_000) -> None:
        if page is None or not callable(getattr(page, "goto", None)):
            raise TypeError("page must be a trusted Playwright synchronous Page")
        if not isinstance(allowed_hosts, tuple) or not allowed_hosts:
            raise ValueError("allowed_hosts must be a non-empty tuple")
        normalized = []
        for host in allowed_hosts:
            if not isinstance(host, str) or not host or host != host.lower():
                raise ValueError("Allowed hosts must be lowercase hostnames")
            if "/" in host or ":" in host or "@" in host or host.endswith("."):
                raise ValueError("Allowed hosts must be bare DNS hostnames")
            try:
                ipaddress.ip_address(host)
            except ValueError:
                pass
            else:
                raise ValueError("IP-literal hosts are not allowed")
            normalized.append(host)
        if len(set(normalized)) != len(normalized):
            raise ValueError("allowed_hosts cannot contain duplicates")
        if type(timeout_ms) is not int or not 1_000 <= timeout_ms <= 60_000:
            raise ValueError("timeout_ms must be between 1000 and 60000")
        self.page = page
        self.allowed_hosts = tuple(normalized)
        self.timeout_ms = timeout_ms
        route = getattr(page, "route", None)
        if not callable(route):
            raise TypeError("page must support request routing")
        route("**/*", self._guard_route)
        page.set_default_navigation_timeout(timeout_ms)

    def _allowed_url(self, url: str) -> bool:
        try:
            parsed = urlsplit(url)
            if parsed.scheme != "https" or not parsed.hostname:
                return False
            if parsed.username is not None or parsed.password is not None:
                return False
            host = parsed.hostname.lower()
            try:
                address = ipaddress.ip_address(host)
            except ValueError:
                address = None
            if address is not None and (address.is_private or address.is_loopback or address.is_link_local):
                return False
            return any(host == allowed or host.endswith("." + allowed) for allowed in self.allowed_hosts)
        except (TypeError, ValueError):
            return False

    def _guard_route(self, route: Any) -> None:
        try:
            if self._allowed_url(route.request.url):
                route.continue_()
            else:
                route.abort()
        except Exception:
            try:
                route.abort()
            except Exception:
                pass

    def open_page(self, arguments: Mapping[str, Any]) -> dict[str, Any]:
        url = arguments["url"]
        if not self._allowed_url(url):
            raise BrowserAccessError("URL is not HTTPS or its host is outside the trusted allowlist")
        try:
            self.page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
        except Exception as exc:
            raise BrowserAccessError("Navigation failed or was blocked by the browser policy") from exc
        final_url = self.page.url
        if not self._allowed_url(final_url):
            raise BrowserAccessError("Navigation ended outside the trusted host allowlist")
        return self.read_page({})

    def read_page(self, arguments: Mapping[str, Any] | None = None) -> dict[str, Any]:
        current_url = self.page.url
        if not self._allowed_url(current_url):
            raise BrowserAccessError("Current page is outside the trusted host allowlist")
        try:
            title = self.page.title()
            body_text = self.page.locator("body").inner_text(timeout=self.timeout_ms)
            links = self.page.eval_on_selector_all(
                "a[href]",
                "(nodes) => nodes.slice(0, 100).map(a => ({text: (a.innerText || '').trim().slice(0, 200), href: a.href}))",
            )
        except Exception as exc:
            raise BrowserAccessError("Page content could not be read") from exc
        safe_links = [
            {"text": item.get("text", ""), "href": item.get("href", "")}
            for item in links
            if isinstance(item, dict) and self._allowed_url(item.get("href", ""))
        ][:MAX_LINKS]
        return {
            "url": current_url,
            "title": str(title)[:512],
            "text": str(body_text)[:MAX_PAGE_TEXT_CHARS],
            "links": safe_links,
            "content_trust": "untrusted_webpage_data",
            "interaction": "read_only",
        }

    def click(self, arguments: Mapping[str, Any]) -> dict[str, Any]:
        """Click one uniquely matched element; executor must require exact approval."""
        selector = arguments["selector"]
        if not isinstance(selector, str) or not selector.strip() or len(selector) > 512:
            raise ValueError("selector must be a non-empty string up to 512 characters")
        if not self._allowed_url(self.page.url):
            raise BrowserAccessError("Current page is outside the trusted host allowlist")
        try:
            locator = self.page.locator(selector)
            count = locator.count()
            if count != 1:
                raise BrowserAccessError("Selector must match exactly one element")
            locator.click(timeout=self.timeout_ms)
            final_url = self.page.url
            if not self._allowed_url(final_url):
                raise BrowserAccessError("Click navigated outside the trusted host allowlist")
            return {"action": "click", "selector": selector, "url": final_url}
        except BrowserAccessError:
            raise
        except Exception as exc:
            raise BrowserAccessError("Approved click could not be completed") from exc

    def fill(self, arguments: Mapping[str, Any]) -> dict[str, Any]:
        """Fill one visible non-secret text field; executor must require approval."""
        selector = arguments["selector"]
        value = arguments["value"]
        if not isinstance(selector, str) or not selector.strip() or len(selector) > 512:
            raise ValueError("selector must be a non-empty string up to 512 characters")
        if not isinstance(value, str) or len(value) > 2000:
            raise ValueError("value must be text up to 2000 characters")
        if not self._allowed_url(self.page.url):
            raise BrowserAccessError("Current page is outside the trusted host allowlist")
        try:
            locator = self.page.locator(selector)
            if locator.count() != 1:
                raise BrowserAccessError("Selector must match exactly one element")
            input_type = (locator.get_attribute("type") or "text").lower()
            if input_type in {"password", "hidden", "file", "submit", "button", "image"}:
                raise BrowserAccessError("This field type cannot be filled by Agent Mode")
            locator.fill(value, timeout=self.timeout_ms)
            return {
                "action": "fill", "selector": selector,
                "characters_written": len(value), "url": self.page.url,
            }
        except BrowserAccessError:
            raise
        except Exception as exc:
            raise BrowserAccessError("Approved field fill could not be completed") from exc

    def register(self, registry: ToolRegistry) -> None:
        registry.register(ToolSpec(
            "browser.open_page", self.open_page, PermissionTier.READ_ONLY,
            "Open an HTTPS page on the explicitly allowlisted hosts and read its content.",
            argument_types={"url": str}, required_arguments=("url",),
        ))
        registry.register(ToolSpec(
            "browser.read_page", self.read_page, PermissionTier.READ_ONLY,
            "Read the current allowlisted page without interacting with controls.",
            argument_types={}, required_arguments=(),
        ))
        registry.register(ToolSpec(
            "browser.click", self.click, PermissionTier.EXTERNAL,
            "Click exactly one selected element; requires a fresh action-specific user approval.",
            argument_types={"selector": str}, required_arguments=("selector",),
        ))
        registry.register(ToolSpec(
            "browser.fill", self.fill, PermissionTier.EXTERNAL,
            "Fill one non-secret text field; requires a fresh action-specific user approval.",
            argument_types={"selector": str, "value": str},
            required_arguments=("selector", "value"),
        ))
