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


    @staticmethod
    def _classify_field(metadata: Mapping[str, Any]) -> tuple[str, str]:
        """Classify using field metadata only; never read or return entered values."""
        kind = str(metadata.get("type", "text")).lower()
        autocomplete = str(metadata.get("autocomplete", "")).lower()
        text = " ".join(str(metadata.get(key, "")) for key in (
            "name", "id", "placeholder", "aria_label", "label", "autocomplete"
        )).casefold()

        blocked_terms = (
            "password", "passwd", "parola", "şifre", "sifre",
            "credit card", "card number", "cc-number", "iban", "swift",
            "bank", "banka", "kart numarası", "kart no", "cvv", "cvc",
            "security code", "routing number", "routing", "account number",
            "account holder", "cardholder", "card holder", "name on card",
            "card expiry", "card expiration", "expiration date", "expiry date",
            "billing", "payment details", "payment information",
            "ssn", "national id", "identity", "identity number",
            "tax id", "tax number", "national insurance", "driver license",
            "license number", "biometric", "sort code", "bank account",
            "tc kimlik", "kimlik no", "passport", "pasaport",
            "address", "street", "postal", "zip code", "telefon", "phone",
            "email", "e-mail", "eposta", "e-posta", "health", "medical",
            "sağlık", "adres", "ev adresi",
        )
        autocomplete_tokens = set(autocomplete.split())
        sensitive_autocomplete = {
            "current-password", "new-password", "cc-number", "cc-exp",
            "cc-exp-month", "cc-exp-year", "cc-csc", "cc-name",
            "transaction-amount", "transaction-currency", "street-address",
            "address-line1", "address-line2", "address-level1",
            "address-level2", "postal-code", "tel", "email",
            "one-time-code",
        }
        if kind in {"password", "hidden", "file"} or autocomplete_tokens.intersection(
            sensitive_autocomplete
        ) or any(term in text for term in blocked_terms):
            return "blocked_sensitive", "Bu özel bilgi alanına ARIA dokunmayacak."

        basic_identity = (
            kind == "date"
            or "bday" in autocomplete_tokens
            or autocomplete_tokens.intersection({"given-name", "family-name", "name"})
            or any(term in text for term in (
                "birth date", "date of birth", "birthday", "doğum tarihi",
                "dogum tarihi", "first name", "given-name", "last name",
                "family-name", "surname", "soyad", "ad soyad", "isim",
            ))
        )
        if basic_identity:
            return "basic_identity", "Bu alan yalnızca senin verdiğin bilgiyle ve açık onayınla doldurulabilir."

        nickname = any(term in text for term in (
            "nickname", "nick name", "display name", "username", "user name",
            "gamer tag", "gamertag", "player name", "playername",
            "oyuncu adı", "oyuncu adi", "lakap", "rumuz", "takma ad",
        ))
        if nickname:
            return "nickname_choice", "Burayı sen mi yapacaksın, ben mi doldurayım?"

        if kind in {"submit", "button", "image", "reset"}:
            return "non_text_control", "Bu bir metin alanı değil."
        return "ordinary_text", "Bu alan özel bilgi gibi görünmüyor; doldurmadan önce onay gerekir."

    def inspect_fields(self, arguments: Mapping[str, Any] | None = None) -> dict[str, Any]:
        """Inspect visible form-field metadata without reading typed values."""
        if not self._allowed_url(self.page.url):
            raise BrowserAccessError("Current page is outside the trusted host allowlist")
        script = """(nodes) => nodes.slice(0, 150).map((el, index) => {
          const labels = el.labels ? Array.from(el.labels).map(x => x.innerText || '').join(' ') : '';
          const aria = el.getAttribute('aria-label') || '';
          const placeholder = el.getAttribute('placeholder') || '';
          return {
            index,
            tag: el.tagName.toLowerCase(),
            type: el.getAttribute('type') || 'text',
            name: el.getAttribute('name') || '',
            id: el.id || '',
            placeholder: placeholder.slice(0, 160),
            aria_label: aria.slice(0, 160),
            label: labels.slice(0, 240),
            autocomplete: el.getAttribute('autocomplete') || '',
            visible: !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length),
            disabled: !!el.disabled,
            readonly: !!el.readOnly
          };
        })"""
        try:
            fields = self.page.eval_on_selector_all(
                "input, textarea, select, [contenteditable='true']", script
            )
        except Exception as exc:
            raise BrowserAccessError("Form fields could not be inspected") from exc

        inspected = []
        for item in fields:
            if not isinstance(item, dict) or not item.get("visible"):
                continue
            category, instruction = self._classify_field(item)
            inspected.append({
                "index": item.get("index"),
                "tag": item.get("tag"),
                "type": item.get("type"),
                "label": str(item.get("label", ""))[:240],
                "placeholder": str(item.get("placeholder", ""))[:160],
                "category": category,
                "instruction": instruction,
                "disabled": bool(item.get("disabled")),
                "readonly": bool(item.get("readonly")),
                "value_read": False,
            })
        return {
            "url": self.page.url,
            "fields": inspected[:150],
            "field_values_read": False,
            "sensitive_fields_policy": "never_fill",
            "nickname_prompt_policy": "ask_user_before_filling",
            "content_trust": "untrusted_page_metadata",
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
            metadata = locator.evaluate("""el => ({
                type: el.getAttribute('type') || 'text',
                name: el.getAttribute('name') || '',
                id: el.id || '',
                tag: el.tagName.toLowerCase(),
                visible: !!(el.offsetWidth || el.offsetHeight || el.getClientRects().length),
                disabled: !!el.disabled,
                readonly: !!el.readOnly,
                placeholder: el.getAttribute('placeholder') || '',
                aria_label: el.getAttribute('aria-label') || '',
                autocomplete: el.getAttribute('autocomplete') || '',
                label: el.labels ? Array.from(el.labels).map(x => x.innerText || '').join(' ').slice(0, 240) : ''
            })""")
            if not metadata["visible"] or metadata["disabled"] or metadata["readonly"]:
                raise BrowserAccessError("Hidden, disabled, or read-only fields cannot be filled")
            if metadata["tag"] not in {"input", "textarea"}:
                raise BrowserAccessError("Only visible text inputs and textareas can be filled")
            category, instruction = self._classify_field(metadata)
            if category == "blocked_sensitive":
                raise BrowserAccessError("ARIA will not fill sensitive personal or financial fields")
            if category in {"nickname_choice", "basic_identity"}:
                choice = arguments.get("user_choice")
                if choice == "user":
                    return {
                        "status": "user_will_fill",
                        "question": instruction,
                        "field_filled": False,
                    }
                if choice != "aria":
                    question = instruction if category == "nickname_choice" else (
                        "Bu ad veya doğum tarihi alanını sen mi dolduracaksın, ben mi doldurayım?"
                    )
                    return {
                        "status": "needs_user_choice",
                        "question": question,
                        "choices": ["user", "aria"],
                        "field_filled": False,
                    }
            locator.fill(value, timeout=self.timeout_ms)
            return {
                "action": "fill", "selector": selector,
                "characters_written": len(value), "url": self.page.url,
                "field_category": category,
                "user_choice": arguments.get("user_choice"),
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
            "browser.inspect_fields", self.inspect_fields, PermissionTier.READ_ONLY,
            "Inspect visible form-field labels and metadata without reading entered values.",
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
            argument_types={"selector": str, "value": str, "user_choice": str},
            required_arguments=("selector", "value"),
        ))
