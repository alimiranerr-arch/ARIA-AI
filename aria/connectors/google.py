"""Google Drive and Calendar read connectors using OAuth access tokens."""
from __future__ import annotations

from aria.connectors.base import JsonApiClient


class GoogleWorkspaceConnector:
    """Read-only Google Workspace API adapter.

    Configure ARIA_GOOGLE_ACCESS_TOKEN on the server after an OAuth flow.
    Request only Drive/Calendar scopes that the user explicitly selects.
    """

    def __init__(self, access_token: str | None = None, *, transport=None) -> None:
        options = {"token_env": "ARIA_GOOGLE_ACCESS_TOKEN"}
        if access_token is not None:
            options["token"] = access_token
        if transport is not None:
            options["transport"] = transport
        self.drive = JsonApiClient("https://www.googleapis.com", **options)
        self.calendar = self.drive

    def search_drive_files(self, query: str, *, page_size: int = 20):
        if not 1 <= page_size <= 100:
            raise ValueError("page_size must be between 1 and 100.")
        return self.drive.request(
            "/drive/v3/files",
            params={
                "q": query,
                "pageSize": page_size,
                "fields": "files(id,name,mimeType,modifiedTime,webViewLink),nextPageToken",
            },
        )

    def list_calendars(self):
        return self.calendar.request(
            "/calendar/v3/users/me/calendarList",
            params={"maxResults": 100},
        )

    def list_events(self, calendar_id: str = "primary", *, max_results: int = 20):
        if not 1 <= max_results <= 100:
            raise ValueError("max_results must be between 1 and 100.")
        from urllib.parse import quote

        return self.calendar.request(
            "/calendar/v3/calendars/" + quote(calendar_id, safe="") + "/events",
            params={"maxResults": max_results, "singleEvents": "true", "orderBy": "startTime"},
        )
