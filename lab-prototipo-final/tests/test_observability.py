"""Offline checks for the Prometheus and Grafana observability checker."""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from tools.check_observability import check


@pytest.fixture
def payloads():
    return {
        "targets": [
            {"labels": {"job": job}, "health": "up"}
            for job in ("trap", "cilium-agent", "prometheus")
        ],
        "dashboard": {
            "panels": [
                {"id": 1, "targets": [{"expr": "up"}]},
                {"id": 2, "targets": [{"expr": "rate(requests[$__rate_interval])"}]},
            ]
        },
        "query_status": "success",
        "calls": [],
    }


def invoke(payloads):
    def get(url):
        payloads["calls"].append(url)
        if url.endswith("/api/v1/targets"):
            return {"data": {"activeTargets": payloads["targets"]}}
        if url.endswith("/api/dashboards/uid/agent-trap-lab"):
            return {"dashboard": payloads["dashboard"]}
        return {"status": payloads["query_status"], "data": {"result": [{"value": 1}]}}

    return check("http://prom", "http://grafana", get=get)


def test_success_reports_actual_targets_and_queries(payloads):
    payloads["targets"].append({"labels": {"job": "cilium-agent"}, "health": "up"})
    result = invoke(payloads)
    assert result["result"] == "PASS"
    assert result["targets_up"] == 4
    assert result["panels"] == 2
    assert result["queries"] == [{"panel": 1, "series": 1}, {"panel": 2, "series": 1}]
    assert len(payloads["calls"]) == 4
    query = parse_qs(urlsplit(payloads["calls"][-1]).query)["query"][0]
    assert query == "rate(requests[1m])"


def test_missing_target_job(payloads):
    payloads["targets"].pop()
    with pytest.raises(RuntimeError, match="No active targets.*prometheus"):
        invoke(payloads)


def test_down_target(payloads):
    payloads["targets"][0]["health"] = "down"
    with pytest.raises(RuntimeError, match="not up.*trap"):
        invoke(payloads)


@pytest.mark.parametrize("panels", [[], [{"id": 1, "targets": []}]])
def test_missing_dashboard_queries(payloads, panels):
    payloads["dashboard"]["panels"] = panels
    with pytest.raises(RuntimeError, match="no panels|no query expressions"):
        invoke(payloads)


def test_query_error(payloads):
    payloads["query_status"] = "error"
    with pytest.raises(RuntimeError, match="Prometheus query failed"):
        invoke(payloads)


def test_http_status_failure_is_not_parsed_as_success(monkeypatch):
    class Client:
        def __init__(self, **kwargs):
            assert kwargs == {"timeout": 15, "trust_env": False, "follow_redirects": False}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get(self, url):
            return httpx.Response(503, request=httpx.Request("GET", url))

    monkeypatch.setattr("tools.check_observability.httpx.Client", Client)
    with pytest.raises(httpx.HTTPStatusError):
        check("http://prom", "http://grafana")
