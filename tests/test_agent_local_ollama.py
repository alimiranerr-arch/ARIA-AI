import json
from io import BytesIO
from urllib.error import URLError

import pytest

from aria.agent_local_ollama import OllamaLocalPlannerProvider
from aria.agent_planner import TaskPlan
from aria.agent_planner_interface import PlannerProviderError, PlannerRequest, request_plan


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self, limit=-1):
        return self.payload[:limit]


class FakeOpener:
    def __init__(self, payload):
        self.payload = payload
        self.request = None
        self.timeout = None

    def open(self, request, timeout):
        self.request = request
        self.timeout = timeout
        return FakeResponse(self.payload)


def envelope(plan=None):
    plan = plan or {
        "objective": "Research",
        "steps": [{
            "step_id": "lookup",
            "objective": "Find information",
            "tool_name": "search",
            "arguments": {"query": "ARIA"},
            "success_criteria": ["A source is returned"],
        }],
    }
    return json.dumps({"response": json.dumps(plan)}).encode()


def test_local_ollama_provider_uses_loopback_and_parses_plan():
    opener = FakeOpener(envelope())
    provider = OllamaLocalPlannerProvider("qwen2.5:3b", opener=opener)
    plan = request_plan(provider, "Research ARIA", ("search",))
    assert isinstance(plan, TaskPlan)
    assert opener.request.full_url == "http://127.0.0.1:11434/api/generate"
    sent = json.loads(opener.request.data)
    assert sent["model"] == "qwen2.5:3b"
    assert sent["stream"] is False
    assert sent["format"] == "json"
    assert "available_tools" in sent["prompt"]


@pytest.mark.parametrize("endpoint", [
    "https://127.0.0.1:11434",
    "http://example.com:11434",
    "http://127.0.0.1:11434/path",
    "http://user@127.0.0.1:11434",
    "http://127.0.0.1:11434/?x=1",
])
def test_remote_or_ambiguous_endpoints_are_rejected(endpoint):
    with pytest.raises(ValueError, match="loopback"):
        OllamaLocalPlannerProvider("model", endpoint=endpoint)


def test_local_ipv6_loopback_is_supported():
    provider = OllamaLocalPlannerProvider("model", endpoint="http://[::1]:11434")
    assert provider.endpoint == "http://[::1]:11434"


def test_invalid_timeout_is_rejected():
    with pytest.raises(ValueError, match="Timeout"):
        OllamaLocalPlannerProvider("model", timeout_seconds=0)


def test_provider_failure_does_not_leak_transport_details():
    class Broken:
        def open(self, *args, **kwargs):
            raise URLError("private connection detail")

    provider = OllamaLocalPlannerProvider("model", opener=Broken())
    with pytest.raises(PlannerProviderError, match="request failed") as error:
        request_plan(provider, "Research", ("search",))
    assert "private connection detail" not in str(error.value)


def test_model_cannot_inject_unregistered_tool():
    plan = {
        "objective": "Research",
        "steps": [{
            "step_id": "x", "objective": "Run command", "tool_name": "shell",
            "success_criteria": ["Done"],
        }],
    }
    provider = OllamaLocalPlannerProvider("model", opener=FakeOpener(envelope(plan)))
    with pytest.raises(PlannerProviderError, match="allowlist"):
        request_plan(provider, "Research", ("search",))


def test_oversized_http_response_is_rejected():
    provider = OllamaLocalPlannerProvider(
        "model", opener=FakeOpener(b"x" * 131_073)
    )
    with pytest.raises(PlannerProviderError, match="size limit"):
        provider.create_plan(PlannerRequest("goal", ("search",)))


def test_malformed_ollama_envelope_is_rejected():
    provider = OllamaLocalPlannerProvider(
        "model", opener=FakeOpener(b'{"not_response":"x"}')
    )
    with pytest.raises(PlannerProviderError, match="envelope"):
        provider.create_plan(PlannerRequest("goal", ("search",)))
