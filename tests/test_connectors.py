import json

import pytest

from aria.connectors.base import ConnectorError, JsonApiClient
from aria.connectors.github import GitHubConnector
from aria.connectors.google import GoogleWorkspaceConnector
from aria.connectors.microsoft import MicrosoftGraphConnector


class FakeTransport:
    def __init__(self, payload=None, status=200):
        self.payload = payload if payload is not None else {"ok": True}
        self.status = status
        self.calls = []

    def __call__(self, url, method, headers, body):
        self.calls.append((url, method, headers, body))
        return self.status, json.dumps(self.payload).encode("utf-8")


def test_json_api_client_requires_https_origin():
    with pytest.raises(ValueError, match="HTTPS"):
        JsonApiClient("http://example.com", token="secret")


def test_json_api_client_does_not_send_writes_without_approval():
    fake = FakeTransport()
    client = JsonApiClient("https://api.example.com", token="secret", transport=fake)
    with pytest.raises(PermissionError, match="approval"):
        client.request("/v1/items", method="POST", body={"name": "x"})
    assert fake.calls == []


def test_json_api_client_blocks_path_traversal():
    client = JsonApiClient("https://api.example.com", token="secret", transport=FakeTransport())
    with pytest.raises(ValueError, match="safe relative"):
        client.request("/v1/../secrets")


def test_json_api_client_does_not_expose_provider_error_body():
    fake = FakeTransport({"message": "token=very-secret"}, status=403)
    client = JsonApiClient("https://api.example.com", token="secret", transport=fake)
    with pytest.raises(ConnectorError, match="credentials or permissions") as error:
        client.request("/v1/items")
    assert "very-secret" not in str(error.value)


def test_github_connector_reads_repository_metadata():
    fake = FakeTransport({"full_name": "owner/repo"})
    connector = GitHubConnector("test-token", transport=fake)
    assert connector.get_repository("owner", "repo")["full_name"] == "owner/repo"
    url, method, headers, _ = fake.calls[0]
    assert url == "https://api.github.com/repos/owner/repo"
    assert method == "GET"
    assert headers["Authorization"] == "Bearer test-token"


def test_github_connector_pull_request_requires_approval():
    fake = FakeTransport({"number": 7})
    connector = GitHubConnector("test-token", transport=fake)
    with pytest.raises(PermissionError):
        connector.create_pull_request(
            "owner", "repo", title="Test", body="Body",
            head="feature/test", base="main",
        )
    assert fake.calls == []
    result = connector.create_pull_request(
        "owner", "repo", title="Test", body="Body",
        head="feature/test", base="main", approved=True,
    )
    assert result["number"] == 7
    assert fake.calls[0][1] == "POST"


def test_google_connector_uses_drive_and_calendar_api_routes():
    fake = FakeTransport({"files": []})
    connector = GoogleWorkspaceConnector("google-token", transport=fake)
    connector.search_drive_files("name contains 'notes'")
    connector.list_events()
    assert fake.calls[0][0].startswith("https://www.googleapis.com/drive/v3/files?")
    assert fake.calls[1][0].startswith("https://www.googleapis.com/calendar/v3/calendars/primary/events?")


def test_microsoft_connector_uses_graph_routes():
    fake = FakeTransport({"value": []})
    connector = MicrosoftGraphConnector("ms-token", transport=fake)
    connector.list_onedrive_root()
    connector.list_calendar_events()
    assert fake.calls[0][0] == "https://graph.microsoft.com/v1.0/me/drive/root/children"
    assert fake.calls[1][0].startswith("https://graph.microsoft.com/v1.0/me/events?")
