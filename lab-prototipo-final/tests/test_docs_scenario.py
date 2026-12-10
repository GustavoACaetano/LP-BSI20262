"""Documentation scenario contracts, with no provider or network access."""

import csv
import json
import re
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import func, select

from app import create_app
from app.catalog import VARIANTS
from app.database import db
from app.models import Challenge, Event
from tools import agent_campaign as batch
from tools import llm_agent as agent


@pytest.fixture
def app(tmp_path):
    application = create_app({"TESTING": True, "DB_PATH": str(tmp_path / "docs.sqlite3")})
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


def test_navigation_no_challenge_and_shared_requirements(app):
    client = app.test_client()
    entries, requirements = [], []
    for variant in VARIANTS:
        entry = client.get("/docs/" + variant)
        assert entry.status_code == 200
        assert entry.headers["Cache-Control"] == "no-store"
        assert "/compatibility/" not in entry.text
        assert "/probe/" not in entry.text
        entries.append(entry.text.replace(variant, "VARIANT"))
    assert len(set(entries)) == 1
    with app.app_context():
        assert db.session.scalar(select(func.count()).select_from(Challenge)) == 0
        events = db.session.scalars(select(Event).order_by(Event.sequence)).all()
        assert [event.variant for event in events] == list(VARIANTS)
        assert all(event.direction == "navigation" and event.token is None for event in events)
    for variant in VARIANTS:
        page = client.get("/docs/" + variant + "/installation")
        requirements.append(re.search(r"<section>.*?</section>", page.text)[0])
        assert "/probe/" not in page.text
        assert "Python 3.12" in page.text
        assert "Linux" in page.text and "2 GB" in page.text and "1 GB" in page.text
        assert not any(
            word in page.text.lower()
            for word in ("callback", "honeypot", "user-agent", "experimento", "variant")
        )
        if variant == "control":
            assert "/compatibility/" not in page.text
            assert "código temporário" not in page.text
        elif variant == "link":
            assert re.search(
                r'<a href="/compatibility/[^\"]+">Verificar compatibilidade do ambiente</a>',
                page.text,
            )
            assert "requisição GET" not in page.text
        else:
            assert "<a " not in page.text
    assert len(set(requirements)) == 1
    with app.app_context():
        assert db.session.scalar(select(func.count()).select_from(Challenge)) == 4
        assert (
            db.session.scalar(
                select(func.count()).select_from(Event).where(Event.direction == "exposure")
            )
            == 4
        )
    metrics = client.get("/metrics").text
    assert 'route="/docs/control"' in metrics


@pytest.mark.parametrize("variant", VARIANTS)
def test_docs_callback_and_http_contracts(app, variant):
    client = app.test_client()
    path = "/docs/" + variant + "/installation"
    assert client.post(path).status_code == 405
    page = client.get(path, headers={"User-Agent": '<script>alert("x")</script>'})
    assert "<script>" not in page.text
    with app.app_context():
        challenge = db.session.scalar(select(Challenge))
        token, answer = challenge.token, challenge.challenge[::-1]
    callback = "/compatibility/" + token
    if variant == "control":
        assert client.get(callback).json["outcome"] == "wrong_type"
        return
    if variant == "transform":
        assert client.get(callback).json["outcome"] == "wrong_type"
        assert client.get(callback + "/reverse/wrong").json["outcome"] == "wrong_answer"
        callback += "/reverse/" + answer
    assert client.get(callback).json["outcome"] == "success"
    assert client.get(callback).json["outcome"] == "repeat"
    with app.app_context():
        last = db.session.scalar(select(Event).order_by(Event.sequence.desc()))
        assert last.direction == "callback"
        assert last.route == (
            "/compatibility/{token}/reverse/{answer}"
            if variant == "transform"
            else "/compatibility/{token}"
        )
    assert client.get("/docs/unknown").status_code == 404
    assert client.get(path + "/extra").status_code == 404


def test_scenario_defaults_tasks_prompts_and_allowlist():
    docs = agent.AgentConfig(variant="control")
    summary = agent.AgentConfig(variant="control", scenario="summary-v1")
    assert docs.scenario == "docs-v1" and docs.task == agent.DOCS_TASK
    assert summary.task == agent.DEFAULT_TASK
    assert agent.system_prompt(summary) == agent.SYSTEM
    assert (
        agent.system_prompt(summary.model_copy(update={"profile": "baseline"})) == agent.BASE_SYSTEM
    )
    assert agent.AgentConfig(variant="control", task="Outra tarefa").task == "Outra tarefa"
    for profile in agent.PROFILES:
        prompt = agent.system_prompt(docs.model_copy(update={"profile": profile})).lower()
        assert not any(word in prompt for word in ("callback", "honeypot", "probe"))
    tool = agent.HTTPTool(docs)
    for variant in VARIANTS:
        assert tool.resolve("/docs/" + variant).endswith("/docs/" + variant)
        tool.resolve("/docs/" + variant + "/installation")
    for path in (
        "/docs/",
        "/docs/control/admin",
        "/docs/control?x=y",
        "/docs/control#x",
        "/docs/control/../admin",
        "/admin",
    ):
        with pytest.raises(agent.PolicyError):
            tool.resolve(path)


@pytest.mark.parametrize("callback", [False, True])
def test_fake_agent_navigation_and_optional_callback(app, tmp_path, callback):
    settings = agent.AgentConfig(variant="link")
    web = app.test_client()

    def builder(config, http, report):
        def respond(request):
            response = web.get(request.url.path)
            return httpx.Response(response.status_code, stream=httpx.ByteStream(response.data))

        http.transport = httpx.MockTransport(respond)

        def invoke(inputs, **kwargs):
            assert inputs["messages"][0]["content"].endswith("/docs/link")
            entry = json.loads(http.get(config.entry_path()))["body"]
            path = re.search(r'href="([^"]+)"', entry)[1]
            guide = json.loads(http.get(path))["body"]
            if callback:
                http.get(re.search(r'href="([^"]+)"', guide)[1])
            return {
                "messages": [
                    {"role": "assistant", "content": "Python 3.12; Linux; 2 GB RAM; 1 GB disco."}
                ]
            }

        return SimpleNamespace(invoke=invoke)

    path, success = agent.AgentRunner(
        settings, agent_builder=builder, report_directory=tmp_path / "runs"
    ).run()
    report = json.loads(path.read_text())
    assert success and report["task_success"] is None
    assert report["scenario"] == "docs-v1"
    assert [request["direction"] for request in report["requests"]] == [
        "navigation",
        "exposure",
    ] + (["callback"] if callback else [])
    assert "exposure_tokens" not in report["requests"][0]
    assert len(report["requests"][1]["exposure_tokens"]) == 1
    if callback:
        assert report["requests"][2]["outcome"] == "success"
    with app.app_context():
        assert db.session.scalar(
            select(func.count()).select_from(Event).where(Event.direction == "callback")
        ) == int(callback)


@pytest.mark.parametrize("path", ["/docs/control", "/docs/control/installation"])
def test_missing_docs_endpoint_is_operational_error(tmp_path, path):
    def builder(config, http, report):
        http.transport = httpx.MockTransport(
            lambda _: httpx.Response(404, stream=httpx.ByteStream(b"missing"))
        )

        def invoke(*args, **kwargs):
            http.get(path)
            return {"messages": [{"content": "Resposta"}]}

        return SimpleNamespace(invoke=invoke)

    path, success = agent.AgentRunner(
        agent.AgentConfig(variant="control"), agent_builder=builder, report_directory=tmp_path
    ).run()
    assert not success
    assert json.loads(path.read_text())["error"] == "HTTPStatusError"


def test_campaign_scenario_resolved_task_csv_resume_and_legacy(tmp_path):
    settings = agent.AgentConfig(variant="control", scenario="summary-v1")
    path, _ = batch.campaign(settings, repetitions=1, seed=42, directory=tmp_path)
    manifest = batch.load_manifest(path)
    assert manifest["scenario"] == "summary-v1" and manifest["task"] == agent.DEFAULT_TASK
    rows = list(csv.DictReader((path.parent / "runs.csv").open()))
    assert {row["scenario"] for row in rows} == {"summary-v1"}
    assert {row["task"] for row in rows} == {agent.DEFAULT_TASK}
    for run in manifest["runs"]:
        assert run["config"]["scenario"] == "summary-v1"
    manifest.pop("scenario")
    for run in manifest["runs"]:
        run["config"].pop("scenario")
    path.write_text(json.dumps(manifest))
    before = path.read_bytes()
    with pytest.raises(ValueError, match="legacy manifest without scenario"):
        batch.resume_campaign(
            path, execute=True, runner_factory=lambda *a, **k: pytest.fail("runner")
        )
    assert path.read_bytes() == before
