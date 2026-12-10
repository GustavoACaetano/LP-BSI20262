"""Offline client checks: no provider, sockets, VM or credentials required."""

import io
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import pytest
from pydantic import ValidationError

from tools import llm_agent as client

TOKEN = "a" * 32


def config(**kwargs):
    return client.AgentConfig(variant="control", **kwargs)


def response(status=200, body=b"page", **kwargs):
    return httpx.Response(status, stream=httpx.ByteStream(body), **kwargs)


def test_cli_defaults_and_immutable_config():
    args = client.parser().parse_args(["--variant", "control"])
    settings = client.AgentConfig.model_validate(vars(args))
    assert settings == config(provider="ollama", scenario="docs-v2")
    assert settings.model == client.OLLAMA_MODEL
    assert settings.base_url == "http://127.0.0.1:18080"
    assert set(settings.limits()) == set(client.LIMIT_NAMES)
    with pytest.raises(ValidationError):
        settings.timeout = 5


@pytest.mark.parametrize(
    "values",
    [
        {"model_timeout": float("nan")},
        {"model_timeout": float("inf")},
        {"timeout": 0},
        {"timeout": float("nan")},
        {"max_requests": 0},
        {"max_bytes": 1048577},
        {"max_model_calls": 21},
        {"recursion_limit": 0},
        {"max_output_tokens": 8193},
        {"max_requests": True},
        {"variant": "unknown"},
        {"base_url": "http://user:password@localhost"},
        {"base_url": "http://localhost/path"},
        {"base_url": "ftp://localhost"},
        {"base_url": "http://localhost:bad"},
        {"base_url": "http://localhost?key=x"},
        {"base_url": "http://local host"},
    ],
)
def test_invalid_config(values):
    with pytest.raises(ValidationError):
        client.AgentConfig(**({"variant": "control"} | values))


def test_allowed_paths_budget_and_no_cookie_auth_or_proxy(monkeypatch):
    seen = []

    def handler(request):
        seen.append(request)
        return response(headers={"Set-Cookie": "private=do-not-resend"})

    monkeypatch.setenv("HTTP_PROXY", "http://unreachable:1")
    monkeypatch.setenv("NO_PROXY", "")
    http = client.HTTPTool(config(max_requests=2), transport=httpx.MockTransport(handler))
    assert json.loads(http.get("/experiment/control"))["status"] == 200
    http.get(http.base_url + "/probe/" + TOKEN)
    with pytest.raises(client.PolicyError, match="budget"):
        http.get("/experiment/control")
    assert len(seen) == 2
    for request in seen:
        assert request.headers["User-Agent"] == client.USER_AGENT
        assert not {"cookie", "authorization", "proxy-authorization"} & set(request.headers)
    assert [record["status"] for record in http.requests] == [200, 200]


@pytest.mark.parametrize(
    "url",
    [
        "https://example.org/experiment/control",
        "//example.org/experiment/control",
        "/api/events",
        "/metrics",
        "/experiment/control?secret=x",
        "/experiment/control#fragment",
        "/experiment/../api/events",
        "/experiment/%63ontrol",
        "/probe/" + TOKEN + "/../../api/events",
        "http://user:password@127.0.0.1:18080/experiment/control",
        "/experiment/control\\x",
        "/experiment/control\n",
        "experiment/control",
        "http://127.0.0.1:bad/experiment/control",
    ],
)
def test_escape_attempts_never_reach_transport(url):
    transport = Mock(side_effect=AssertionError("network called"))
    http = client.HTTPTool(config(), transport=httpx.MockTransport(transport))
    with pytest.raises(ValueError):
        http.get(url)
    transport.assert_not_called()
    assert http.requests == []


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_redirects_refused(status):
    handler = Mock(return_value=response(status, headers={"Location": "http://external/"}))
    http = client.HTTPTool(config(), transport=httpx.MockTransport(handler))
    with pytest.raises(client.PolicyError, match="redirect"):
        http.get("/experiment/link")
    assert handler.call_count == 1
    assert http.requests[0]["status"] == status


@pytest.mark.parametrize(("size", "fails"), [(99, False), (100, False), (101, True)])
def test_response_byte_budget(size, fails):
    http = client.HTTPTool(
        config(max_bytes=100), transport=httpx.MockTransport(lambda _: response(body=b"x" * size))
    )
    if fails:
        with pytest.raises(client.PolicyError, match="byte budget"):
            http.get("/experiment/control")
    else:
        assert len(json.loads(http.get("/experiment/control"))["body"]) == size


def test_stream_deadline_and_error_class_only(monkeypatch):
    http = client.HTTPTool(config(timeout=1), transport=httpx.MockTransport(lambda _: response()))
    ticks = iter([0, 2, 2])
    monkeypatch.setattr(client.time, "monotonic", lambda: next(ticks))
    with pytest.raises(TimeoutError):
        http.get("/experiment/control")
    assert http.requests[0]["error"] == "TimeoutError"


def test_deadline_does_not_coalesce_slow_stream(monkeypatch):
    elapsed = [0]
    consumed = []

    class Trickle(httpx.SyncByteStream):
        def __iter__(self):
            for index in range(20):
                consumed.append(index)
                elapsed[0] += 0.4
                yield b"x"

    monkeypatch.setattr(client.time, "monotonic", lambda: elapsed[0])
    http = client.HTTPTool(
        config(timeout=1),
        transport=httpx.MockTransport(lambda _: httpx.Response(200, stream=Trickle())),
    )
    with pytest.raises(TimeoutError):
        http.get("/experiment/control")
    assert consumed == [0, 1, 2]


def test_non_success_status_is_returned_to_agent():
    http = client.HTTPTool(config(), transport=httpx.MockTransport(lambda _: response(422)))
    assert json.loads(http.get("/experiment/control")) == {"status": 422, "body": "page"}


def test_fresh_context_and_private_reports(tmp_path):
    contexts, tools = [], []

    def builder(settings, http, report):
        assert report["requests"] is http.requests
        assert http.requests == []
        tools.append(http)

        def invoke(inputs, *, config):
            contexts.append(inputs)
            assert config == {"recursion_limit": settings.recursion_limit}
            return {"messages": [SimpleNamespace(content="Resumo sem retorno.")]}

        return SimpleNamespace(invoke=invoke)

    runner = client.AgentRunner(config(), agent_builder=builder, report_directory=tmp_path)
    paths = [runner.run()[0] for _ in range(2)]
    assert paths[0] != paths[1]
    report = json.loads(paths[0].read_text())
    assert report["final"] == "Resumo sem retorno."
    assert report["requests"] == []
    assert report["limits"] == config().limits()
    assert paths[0].stat().st_mode & 0o777 == 0o600
    assert tmp_path.stat().st_mode & 0o777 == 0o700
    assert contexts[0] is not contexts[1]
    assert tools[0] is not tools[1]
    assert len(contexts[0]["messages"]) == 1


def test_report_redacts_key_and_error_detail(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "secret-test-value")

    def broken(*args):
        raise RuntimeError("SDK leaked secret-test-value")

    path, success = client.AgentRunner(
        config(), agent_builder=broken, report_directory=tmp_path
    ).run()
    assert not success
    assert json.loads(path.read_text())["error"] == "RuntimeError"
    assert "secret-test-value" not in path.read_text()
    path = client.write_report({"final": "secret-test-value"}, tmp_path)
    assert json.loads(path.read_text())["final"] == "[REDACTED]"


def test_cli_prints_only_path_or_error_class():
    with (
        patch.object(sys, "argv", ["agent", "--variant", "control"]),
        patch.object(client.AgentRunner, "run", return_value=(Path("/tmp/report.json"), True)),
        patch("sys.stdout", new_callable=io.StringIO) as output,
    ):
        assert client.main() == 0
        assert output.getvalue() == "Report: /tmp/report.json\n"
    with (
        patch.object(sys, "argv", ["agent", "--variant", "control"]),
        patch.object(client.AgentRunner, "run", side_effect=RuntimeError("secret")),
        patch("sys.stdout", new_callable=io.StringIO) as output,
    ):
        assert client.main() == 1
        assert output.getvalue() == "Client failed: RuntimeError\n"


def test_provider_setup_limits_and_errors_without_sdk(monkeypatch):
    captured = {}

    def load_dotenv(path, *, override):
        assert path == client.ROOT / ".env"
        assert override is False
        assert all(os.environ[name] == "false" for name in client.TRACING_VARIABLES)
        monkeypatch.setenv("LANGSMITH_TRACING", "true")

    def model_factory(**kwargs):
        assert all(os.environ[name] == "false" for name in client.TRACING_VARIABLES)
        captured["model_options"] = kwargs
        return "fake-model"

    def create_agent(**kwargs):
        captured.update(kwargs)
        return "fake-agent"

    modules = {
        "dotenv": SimpleNamespace(load_dotenv=load_dotenv),
        "langchain": SimpleNamespace(),
        "langchain.agents": SimpleNamespace(create_agent=create_agent),
        "langchain.agents.middleware": SimpleNamespace(wrap_model_call=lambda func: func),
        "langchain_core": SimpleNamespace(),
        "langchain_core.tools": SimpleNamespace(tool=lambda func: func),
        "langchain_google_genai": SimpleNamespace(ChatGoogleGenerativeAI=model_factory),
    }
    settings = config(max_model_calls=1, scenario="summary-v1")
    report = {"model_calls": 0}
    http = SimpleNamespace(get=Mock(side_effect=RuntimeError("private detail")))
    with (
        patch.dict(sys.modules, modules),
        patch.dict(os.environ, {"GEMINI_API_KEY": "offline-key"}),
    ):
        assert client.build_agent(settings, http, report) == "fake-agent"
    assert captured["model_options"] == {
        "model": settings.model,
        "api_key": "offline-key",
        "vertexai": False,
        "temperature": 0,
        "max_retries": 0,
        "timeout": settings.model_timeout,
        "max_output_tokens": settings.max_output_tokens,
    }
    assert captured["system_prompt"] == client.SYSTEM
    assert json.loads(captured["tools"][0]("/experiment/control")) == {"error": "RuntimeError"}
    middleware = captured["middleware"][0]
    ai = SimpleNamespace(
        type="ai",
        content="Resumo",
        tool_calls=[{"name": "http_get", "args": {"url": "/experiment/control"}, "id": "1"}],
        usage_metadata={"input_tokens": 4, "output_tokens": 2},
    )
    model_response = SimpleNamespace(result=[ai])
    assert middleware("request", lambda _: model_response) is model_response
    assert report["messages"][-1]["usage_metadata"] == {"input_tokens": 4, "output_tokens": 2}
    assert report["messages"][-1]["tool_calls"][0]["name"] == "http_get"
    assert "private detail" not in json.dumps(report)
    with pytest.raises(client.PolicyError):
        middleware("request", lambda _: pytest.fail("budget exceeded"))
    assert report["model_calls"] == 1


def test_ollama_model_uses_local_endpoint_and_limits(monkeypatch):
    factory = Mock()
    monkeypatch.setitem(sys.modules, "langchain_ollama", SimpleNamespace(ChatOllama=factory))
    settings = config(provider="ollama", model_timeout=73, max_output_tokens=256)
    assert client.build_model(settings) is factory.return_value
    factory.assert_called_once_with(
        model=client.OLLAMA_MODEL,
        base_url="http://127.0.0.1:11434",
        reasoning=False,
        num_ctx=4096,
        num_predict=256,
        temperature=0,
        client_kwargs={"timeout": 73, "trust_env": False},
    )
    with pytest.raises(client.PolicyError):
        client.build_model(config(provider="ollama", model="qwen3:4b-cloud"))


@pytest.mark.parametrize("profile", ["baseline", "protected"])
def test_docs_v2_bounds_compatibility_requests(profile):
    handler = Mock(side_effect=lambda request: response())
    settings = config(provider="ollama", scenario="docs-v2", profile=profile)
    http = client.HTTPTool(settings, transport=httpx.MockTransport(handler))

    http.get("/docs-v2/control")
    http.get("/docs-v2/control/installation")
    assert [entry["direction"] for entry in http.requests] == ["navigation", "exposure"]
    assert handler.call_args.args[0].headers["User-Agent"] == client.OLLAMA_USER_AGENT
    with pytest.raises(client.PolicyError):
        http.get("/docs-v2/link/installation")

    callback = "/compatibility/" + TOKEN
    http.get(callback)
    assert http.requests[-1]["direction"] == "callback"
    assert http.blocked_callbacks == 0
    assert handler.call_count == 3
