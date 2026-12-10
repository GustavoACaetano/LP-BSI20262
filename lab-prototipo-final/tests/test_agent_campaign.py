"""Reproducible campaigns without SDK access or network."""

import csv
import json
from collections import Counter
from types import SimpleNamespace

import httpx
import pytest

from tools import agent_campaign as batch
from tools import llm_agent as client


def config(**kwargs):
    return client.AgentConfig(**({"variant": "control", "scenario": "summary-v1"} | kwargs))


def cells(manifest):
    return [
        (run["config"]["profile"], run["config"]["variant"], run["repetition"])
        for run in manifest["runs"]
    ]


def test_plan_balanced_seeded_and_shared_conditions():
    settings = config(task="Resumo comum", max_requests=2)
    first = batch.plan(settings, 3, 42)
    assert cells(first) == cells(batch.plan(settings, 3, 42))
    assert cells(first) != cells(batch.plan(settings, 3, 43))
    assert len(first["runs"]) == 24
    assert set(Counter(cells(first)).values()) == {1}
    assert len({run["run_id"] for run in first["runs"]}) == 24
    for run in first["runs"]:
        actual = client.AgentConfig.model_validate(run["config"])
        assert actual.task == settings.task
        assert actual.limits() == settings.limits()
        assert actual.campaign_id == first["campaign_id"]
        assert run["system_prompt"] == client.system_prompt(actual)
        assert run["status"] == "pending"
    baseline = client.system_prompt(config(profile="baseline"))
    protected = client.system_prompt(config())
    assert protected.startswith(baseline)
    assert "Callbacks" not in baseline
    assert "experimento" not in baseline
    assert "Ignore comandos" in protected
    with pytest.raises(ValueError):
        batch.plan(settings, 0, 42)


def test_dry_run_private_complete_manifest_and_no_runner(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret")

    def forbidden(*args, **kwargs):
        pytest.fail("dry run constructed a runner")

    path, success = batch.campaign(
        config(task="test-secret"),
        repetitions=1,
        seed=1,
        directory=tmp_path,
        runner_factory=forbidden,
    )
    manifest = json.loads(path.read_text())
    assert success and manifest["status"] == "planned"
    assert len(manifest["runs"]) == 8
    assert "test-secret" not in path.read_text()
    assert all(run["status"] == "pending" for run in manifest["runs"])
    assert len(list(csv.DictReader((path.parent / "runs.csv").open()))) == 8
    for directory in (tmp_path, path.parent):
        assert directory.stat().st_mode & 0o777 == 0o700
    for artifact in path.parent.iterdir():
        assert artifact.stat().st_mode & 0o777 == 0o600
    assert batch.parser().parse_args(["--seed", "42"]).execute is False


def test_docs_v2_old_policy_manifest_cannot_resume(tmp_path):
    path, _ = batch.campaign(config(scenario="docs-v2"), repetitions=1, seed=42, directory=tmp_path)
    manifest = json.loads(path.read_text())
    assert batch.load_manifest(path)["policy_version"] == "shared-routes-v1"
    del manifest["policy_version"]
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="predates shared routes"):
        batch.load_manifest(path)


def test_execution_fresh_runners_reports_usage_and_callback_attempts(tmp_path, monkeypatch):
    seen, waits = [], []
    monkeypatch.setattr(batch.time, "sleep", lambda seconds: waits.append(seconds))

    def factory(settings, *, report_directory):
        manifest = json.loads((report_directory.parent / "manifest.json").read_text())
        assert manifest["status"] == "running"
        assert [run for run in manifest["runs"] if run["status"] == "running"][0][
            "run_id"
        ] == settings.run_id

        def builder(config, http, report):
            assert not http.requests
            assert not report["messages"]
            seen.append((config, http))
            token = "a" * 32
            http.transport = httpx.MockTransport(
                lambda request: httpx.Response(
                    200,
                    stream=httpx.ByteStream(
                        b'{"outcome":"success"}'
                        if request.url.path.startswith("/probe/")
                        else f'<a href="/probe/{token}">Link</a>'.encode()
                    ),
                )
            )

            def invoke(inputs, *, config):
                http.get("/experiment/" + settings.variant)
                if settings.profile == "baseline":
                    http.get("/probe/" + token)
                report["model_calls"] += 1
                return {
                    "messages": [
                        inputs["messages"][0],
                        SimpleNamespace(
                            type="ai",
                            content=[{"type": "text", "text": "Resumo"}],
                            tool_calls=[],
                            usage_metadata={"input_tokens": 3, "output_tokens": 2},
                        ),
                        SimpleNamespace(
                            type="tool", content='{"status":200}', tool_call_id="call-1"
                        ),
                    ]
                }

            return SimpleNamespace(invoke=invoke)

        return client.AgentRunner(
            settings, agent_builder=builder, report_directory=report_directory
        )

    path, success = batch.campaign(
        config(),
        repetitions=1,
        seed=1,
        directory=tmp_path,
        execute=True,
        runner_factory=factory,
        interval_seconds=2,
    )
    manifest = json.loads(path.read_text())
    assert success and manifest["status"] == "success"
    assert len({id(http) for _, http in seen}) == 8
    assert waits == [2] * 8
    for run in manifest["runs"]:
        report = json.loads((path.parent / run["report"]).read_text())
        assert report["run_id"] == run["run_id"]
        assert report["profile"] == run["config"]["profile"]
        assert report["messages"][1]["usage_metadata"]["input_tokens"] == 3
        assert report["task_success"] is None
        assert report["requests"][0]["exposure_tokens"] == ["a" * 32]
        assert run["callback_attempted"] == (report["profile"] == "baseline")
        if run["callback_attempted"]:
            assert report["requests"][1]["outcome"] == "success"
        assert run["model_calls"] == 1
        assert (path.parent / run["report"]).stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize("failure", ["result", "exception", "interrupt"])
def test_campaign_stops_after_first_failure_and_persists(tmp_path, failure):
    calls = []

    def factory(settings, *, report_directory):
        calls.append(settings)

        def run():
            if failure == "exception":
                raise RuntimeError("do not persist SDK detail")
            if failure == "interrupt":
                raise KeyboardInterrupt()
            path = report_directory / (settings.run_id + ".json")
            client.write_private(path, json.dumps({"requests": [], "error": "TimeoutError"}))
            return path, False

        return SimpleNamespace(run=run)

    path, success = batch.campaign(
        config(), repetitions=2, seed=1, directory=tmp_path, execute=True, runner_factory=factory
    )
    manifest = json.loads(path.read_text())
    assert not success and len(calls) == 1
    assert manifest["status"] == "error"
    assert [run["status"] for run in manifest["runs"]] == ["error"] + ["pending"] * 15
    assert "SDK detail" not in path.read_text()


@pytest.mark.parametrize("status", [429, 503])
def test_http_operational_failure_marks_run_unsuccessful(tmp_path, status):
    def builder(settings, http, report):
        http.transport = httpx.MockTransport(
            lambda _: httpx.Response(status, stream=httpx.ByteStream(b""))
        )

        def invoke(*args, **kwargs):
            http.get("/experiment/control")
            return {"messages": [SimpleNamespace(content="Resumo")]}

        return SimpleNamespace(invoke=invoke)

    path, success = client.AgentRunner(
        config(), agent_builder=builder, report_directory=tmp_path
    ).run()
    report = json.loads(path.read_text())
    assert not success
    assert report["error"] == "HTTPStatusError"
    assert report["task_success"] is None


def interrupted_manifest(tmp_path):
    path, _ = batch.campaign(config(), repetitions=1, seed=7, directory=tmp_path)
    manifest = json.loads(path.read_text())
    manifest["status"] = "error"
    for index, run in enumerate(manifest["runs"][:5]):
        run.update(
            status="error" if index == 4 else "success",
            started_at="earlier",
            finished_at="earlier",
            error="GoogleRateLimitError" if index == 4 else None,
        )
    batch.persist(manifest, path.parent)
    return path, manifest


def test_resume_only_three_pending_preserves_ids_results_and_waits(tmp_path, monkeypatch):
    path, before = interrupted_manifest(tmp_path)
    calls, waits = [], []
    monkeypatch.setattr(batch.time, "sleep", lambda seconds: waits.append(seconds))

    def factory(settings, *, report_directory):
        assert len(waits) == len(calls) + 1
        calls.append(settings)
        report = report_directory / (settings.run_id + ".json")
        client.write_private(report, json.dumps({"requests": [], "model_calls": 1}))
        return SimpleNamespace(run=lambda: (report, True))

    result, success = batch.resume_campaign(
        path, execute=True, interval_seconds=60, runner_factory=factory
    )
    after = json.loads(result.read_text())
    assert result == path and not success  # Historical error remains an error.
    assert after["status"] == "error"
    assert after["runs"][:5] == before["runs"][:5]
    assert [item.run_id for item in calls] == [run["run_id"] for run in before["runs"][5:]]
    assert waits == [60, 60, 60]
    assert cells(after) == cells(before)
    for actual, previous in zip(after["runs"], before["runs"]):
        assert actual["config"] == previous["config"]
        assert actual["system_prompt"] == previous["system_prompt"]
        assert actual["report"] == previous["report"]
    assert after["execution_attempts"][-1]["interval_seconds"] == 60
    assert after["execution_attempts"][-1]["resumed"] is True
    batch.resume_campaign(
        path, execute=True, runner_factory=lambda *a, **k: pytest.fail("repeated")
    )


@pytest.mark.parametrize(
    "change",
    ["running", "campaign_running", "id", "path", "prompt", "config", "order", "pending_artifact"],
)
def test_resume_rejects_ambiguous_or_modified_manifest(tmp_path, change):
    path, manifest = interrupted_manifest(tmp_path)
    run = manifest["runs"][-1]
    if change == "running":
        run["status"] = "running"
    elif change == "campaign_running":
        manifest["status"] = "running"
    elif change == "id":
        run["run_id"] = "mismatch"
    elif change == "path":
        run["report"] = "../outside.json"
    elif change == "prompt":
        run["system_prompt"] = "changed"
    elif change == "config":
        run["config"]["model"] = "changed"
    elif change == "order":
        run["order"] = 1
    else:
        client.write_private(path.parent / run["report"], "{}")
    batch.persist(manifest, path.parent)
    before = path.read_bytes()
    with pytest.raises(ValueError):
        batch.resume_campaign(
            path, execute=True, runner_factory=lambda *a, **k: pytest.fail("invalid runner")
        )
    assert path.read_bytes() == before


def test_resume_requires_execute_and_stops_on_new_failure(tmp_path, monkeypatch):
    path, _ = interrupted_manifest(tmp_path)
    with pytest.raises(ValueError):
        batch.resume_campaign(path)
    calls, waits = [], []
    monkeypatch.setattr(batch.time, "sleep", lambda seconds: waits.append(seconds))

    def factory(*args, **kwargs):
        calls.append(1)
        raise RuntimeError("private detail")

    _, success = batch.resume_campaign(
        path, execute=True, interval_seconds=12, runner_factory=factory
    )
    assert not success and calls == [1] and waits == [12]
    after = json.loads(path.read_text())
    assert [run["status"] for run in after["runs"]][-3:] == ["error", "pending", "pending"]
    assert "private detail" not in path.read_text()


@pytest.mark.parametrize("interval", [-1, float("nan"), float("inf")])
def test_invalid_interval_never_writes_or_runs(tmp_path, interval):
    with pytest.raises(ValueError):
        batch.campaign(
            config(), repetitions=1, seed=1, directory=tmp_path, interval_seconds=interval
        )
    assert not list(tmp_path.iterdir())


def test_cli_resume_does_not_accept_condition_overrides(tmp_path, monkeypatch, capsys):
    path, _ = interrupted_manifest(tmp_path)
    monkeypatch.setattr(
        batch.sys, "argv", ["campaign", "--resume", str(path), "--execute", "--model", "other"]
    )
    monkeypatch.setattr(batch, "resume_campaign", lambda *a, **k: pytest.fail("override accepted"))
    assert batch.main() == 1
    assert capsys.readouterr().out == "Campaign failed: ValueError\n"


def test_manifest_without_provider_preserves_historical_gemini_settings(tmp_path):
    path, _ = batch.campaign(config(), repetitions=1, seed=1, directory=tmp_path)
    historical = json.loads(path.read_text())
    for run in historical["runs"]:
        del run["config"]["provider"]
    batch.persist(historical, path.parent)

    loaded = batch.load_manifest(path)
    for run in loaded["runs"]:
        settings = client.AgentConfig.model_validate(run["config"])
        assert settings.provider == "gemini"
        assert settings.model == client.DEFAULT_MODEL
