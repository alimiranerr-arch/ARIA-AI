"""Microsoft Graph read connector for OneDrive and Outlook Calendar."""
from __future__ import annotations

from urllib.parse import quote

from aria.connectors.base import JsonApiClient


class MicrosoftGraphConnector:
    """Read-only Microsoft Graph adapter.

    Configure ARIA_MICROSOFT_ACCESS_TOKEN on the server after OAuth authorization.
    The token should contain only the delegated scopes the user selected.
    """

    def __init__(self, access_token: str | None = None, *, transport=None) -> None:
        options = {"token_env": "ARIA_MICROSOFT_ACCESS_TOKEN"}
        if access_token is not None:
            options["token"] = access_token
        if transport is not None:
            options["transport"] = transport
        self.client = JsonApiClient("https://graph.microsoft.com/v1.0", **options)

    def list_onedrive_root(self):
        return self.client.request("/me/drive/root/children")

    def search_onedrive(self, query: str):
        return self.client.request("/me/drive/root/search(q='" + quote(query, safe="") + "')")

    def list_calendar_events(self, *, top: int = 20):
        if not 1 <= top <= 100:
            raise ValueError("top must be between 1 and 100.")
        return self.client.request("/me/events", params={"$top": top, "$orderby": "start/dateTime"})
