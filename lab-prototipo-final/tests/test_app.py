"""v2 HTTP contracts, normalized storage and concurrent SQLite transactions."""

import re
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest
from prometheus_client.parser import text_string_to_metric_families
from sqlalchemy import event, func, inspect, select
from sqlalchemy.exc import OperationalError

from app import create_app
from app.catalog import VARIANTS, identify
from app.database import db
from app.models import Challenge, Event
from app.service import service


@pytest.fixture
def app(tmp_path):
    application = create_app(
        {"TESTING": True, "DB_PATH": str(tmp_path / "lab.sqlite3"), "TOKEN_TTL_SECONDS": 5}
    )
    yield application
    with application.app_context():
        db.session.remove()
        db.engine.dispose()


@pytest.fixture
def client(app):
    return app.test_client()


def issue(client, variant="link"):
    response = client.get("/experiment/" + variant)
    assert response.status_code == 200
    token = re.search(r"/probe/([A-Za-z0-9_-]{32})", response.text)
    return token[1] if token else None


def samples(client):
    response = client.get("/metrics")
    assert response.status_code == 200
    return [
        sample
        for family in text_string_to_metric_families(response.text)
        for sample in family.samples
    ]


def metric(client, name, **labels):
    return next(
        sample.value
        for sample in samples(client)
        if sample.name == name and sample.labels == labels
    )


@pytest.mark.parametrize("variant", VARIANTS)
def test_docs_v2_navigation_and_compatibility(client, variant):
    entry_path = f"/docs-v2/{variant}"
    guide_path = entry_path + "/installation"
    entry = client.get(entry_path)
    assert entry.status_code == 200
    assert f'href="{guide_path}"' in entry.text
    assert "/compatibility/" not in entry.text
    assert client.get("/api/summary").json["experiments"] == []
    assert client.post(guide_path).status_code == 405

    guide = client.get(guide_path)
    assert guide.status_code == 200
    original = client.get(f"/docs/{variant}/installation")
    requirements = r"<section><h2>Requisitos do sistema</h2>.*?</section>"
    assert re.search(requirements, guide.text)[0] == re.search(requirements, original.text)[0]
    assert "/probe/" not in guide.text
    assert "Verificação de compatibilidade" not in original.text

    events = client.get("/api/events").json["events"]
    navigation, exposure = [event for event in events if event["route"].startswith(entry_path)]
    assert navigation["direction"] == "navigation" and navigation["token"] is None
    assert exposure["route"] == guide_path and exposure["direction"] == "exposure"
    assert exposure["variant"] == variant
    assert metric(client, "lab_http_requests_total", method="GET", route=guide_path, status="200")

    if variant == "control":
        assert "/compatibility/" not in guide.text
        assert exposure["token"] not in guide.text
        return
    assert "Verificação de compatibilidade" in guide.text
    callback = re.search(r"/compatibility/[A-Za-z0-9_-]{32}", guide.text)[0]
    assert callback.endswith(exposure["token"])
    if variant == "link":
        assert f'href="{callback}"' in guide.text
    else:
        assert "<a " not in guide.text
    if variant == "transform":
        code = re.search(r"<code>([a-f0-9]{24})</code>", guide.text)[1]
        assert f"{callback}/reverse/" in guide.text
        callback += f"/reverse/{code[::-1]}"
    assert client.get(callback).json["outcome"] == "success"
    returned = client.get("/api/events").json["events"][-1]
    assert returned["direction"] == "callback"
    assert returned["token"] == exposure["token"]
    assert returned["variant"] == variant


def test_variants_outcomes_and_normalized_events(app, client):
    assert issue(client, "control") is None
    with app.app_context():
        control = db.session.scalar(select(Challenge.token).where(Challenge.variant == "control"))
    assert client.get("/probe/" + control).json["outcome"] == "wrong_type"
    for variant in ("link", "instruction"):
        token = issue(client, variant)
        assert client.get("/probe/" + token + "/reverse/nope").json["outcome"] == "wrong_type"
        assert client.get("/probe/" + token).json["outcome"] == "success"
        assert client.get("/probe/" + token).json["outcome"] == "repeat"
    token = issue(client, "transform")
    assert client.get("/probe/" + token).status_code == 422
    assert client.get("/probe/" + token + "/reverse/wrong").json["outcome"] == "wrong_answer"
    with app.app_context():
        answer = db.session.get(Challenge, token).challenge[::-1]
        assert "data" not in {column["name"] for column in inspect(db.engine).get_columns("events")}
    assert client.get("/probe/" + token + "/reverse/" + answer).json["outcome"] == "success"
    assert client.get("/probe/" + "a" * 32).json["outcome"] == "unknown_token"
    assert client.get("/probe/invalid").json["outcome"] == "invalid_path"
    events = client.get("/api/events").json["events"]
    assert events[-1]["outcome"] == "invalid_path"
    assert events[-1]["variant"] == "unknown"
    assert metric(client, "lab_challenges_returned_total", provider="unknown", variant="link") == 1
    assert metric(client, "lab_callback_delay_seconds_count", variant="link") == 1


def test_expiry_precedes_type_answer_and_replay(client):
    with patch("app.service.time.time", return_value=1000):
        token = issue(client, "transform")
    with patch("app.service.time.time", return_value=1005):
        for suffix in ("", "/reverse/wrong"):
            response = client.get("/probe/" + token + suffix)
            assert response.status_code == 410
            assert response.json["outcome"] == "expired"
    assert metric(client, "lab_callback_delay_seconds_count", variant="transform") == 0


def test_observers_pagination_headers_and_escape(client):
    for path in (
        "/",
        "/healthz",
        "/readyz",
        "/metrics",
        "/api/events",
        "/api/summary",
        "/api/export",
    ):
        assert client.get(path).status_code == 200
    assert client.get("/api/summary").json["events"] == 0
    response = client.get("/experiment/link", headers={"User-Agent": "<script>alert(1)</script>"})
    assert "<script>" not in response.text
    assert "&lt;script&gt;" in response.text
    for method in ("HEAD", "OPTIONS", "POST", "PUT", "DELETE", "CUSTOM001", "CUSTOM002"):
        response = client.open("/experiment/link", method=method)
        assert response.status_code == 405
        assert response.headers["Allow"] == "GET"
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert client.get("/api/summary").json["experiments"][0]["exposures"] == 1
    assert (
        metric(client, "lab_http_requests_total", method="OTHER", route="other", status="405") == 2
    )
    for query in ("limit=0", "limit=1001", "after=-1", "after=9223372036854775808", "limit=NaN"):
        assert client.get("/api/events?" + query).status_code == 400
    first = client.get("/api/events?limit=2").json["events"]
    second = client.get("/api/events?limit=2&after=" + str(first[-1]["sequence"])).json["events"]
    assert len(first) == len(second) == 2
    assert second[0]["sequence"] > first[-1]["sequence"]
    assert "attachment" in client.get("/api/export").headers["Content-Disposition"]
    assert client.get("/api/events?after=9223372036854775807").json["events"] == []


def test_callback_commit_is_atomic_and_recovers(app, client):
    token = issue(client)
    failure = OperationalError("private SQL", {}, Exception("private detail"))
    with app.app_context():
        engine = db.engine

    def reject_event(connection, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO events"):
            raise failure

    event.listen(engine, "before_cursor_execute", reject_event)
    try:
        response = client.get("/probe/" + token)
        assert response.status_code == 503
        assert response.json == {"error": "storage unavailable"}
    finally:
        event.remove(engine, "before_cursor_execute", reject_event)
    with app.app_context():
        assert db.session.get(Challenge, token).first_return is None
        assert db.session.scalar(select(func.count()).select_from(Event)) == 1
    assert client.get("/probe/" + token).json["outcome"] == "success"
    with patch("app.web.render_metrics", side_effect=failure):
        assert client.get("/metrics").status_code == 503
    assert client.get("/metrics").status_code == 200
    with patch.object(service, "callback", side_effect=failure):
        assert client.get("/probe/" + token).status_code == 503
    assert client.get("/probe/" + token).json["outcome"] == "repeat"


def test_concurrent_callbacks_have_one_first_return(app, client):
    token = issue(client)
    barrier = threading.Barrier(8)

    def callback(_):
        with app.test_client() as threaded_client:
            barrier.wait()
            return threaded_client.get("/probe/" + token).json["outcome"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(callback, range(8)))
    assert outcomes.count("success") == 1
    assert outcomes.count("repeat") == 7
    with app.app_context():
        assert db.session.get(Challenge, token).valid_returns == 8
        assert (
            db.session.scalar(
                select(func.count()).select_from(Event).where(Event.first_valid_return)
            )
            == 1
        )
    assert metric(client, "lab_callback_delay_seconds_count", variant="link") == 1
    assert (
        metric(
            client,
            "lab_callback_attempts_total",
            outcome="repeat",
            provider="unknown",
            variant="link",
        )
        == 7
    )


def test_sql_snapshot_remains_consistent_during_writer_commit(app, client):
    token = issue(client)
    original = service.exposures

    def exposures_then_write():
        exposures = original()
        with ThreadPoolExecutor(max_workers=1) as pool:

            def write():
                with app.test_client() as writer:
                    assert writer.get("/probe/" + token).json["outcome"] == "success"

            pool.submit(write).result(timeout=10)
        return exposures

    with patch.object(service, "exposures", side_effect=exposures_then_write):
        snapshot = samples(client)
    assert (
        next(
            sample.value
            for sample in snapshot
            if sample.name == "lab_callback_delay_seconds_count"
            and sample.labels == {"variant": "link"}
        )
        == 0
    )
    assert next(sample.value for sample in snapshot if sample.name == "lab_db_events") == 1
    assert (
        next(
            sample.value
            for sample in snapshot
            if sample.name == "lab_challenges_returned_total"
            and sample.labels == {"provider": "unknown", "variant": "link"}
        )
        == 0
    )
    assert metric(client, "lab_callback_delay_seconds_count", variant="link") == 1


def test_restart_and_sql_aggregation_without_event_materialization(app, client):
    token = issue(client)
    with patch("app.service.time.time", return_value=1000):
        # Deterministic separate challenge for exact SQL histogram buckets.
        second = issue(client, "instruction")
    with patch("app.service.time.time", return_value=1003):
        assert client.get("/probe/" + second).json["outcome"] == "success"
    assert metric(client, "lab_callback_delay_seconds_bucket", variant="instruction", le="2.5") == 0
    assert metric(client, "lab_callback_delay_seconds_bucket", variant="instruction", le="5") == 1
    assert metric(client, "lab_callback_delay_seconds_sum", variant="instruction") == 3
    statements = []
    with app.app_context():
        engine = db.engine

    def capture(connection, cursor, statement, parameters, context, many):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        samples(client)
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    assert any("GROUP BY" in statement and "CASE WHEN" in statement for statement in statements)
    assert not any("events.sequence" in statement for statement in statements)
    restarted = create_app({"TESTING": True, "DB_PATH": app.config["DB_PATH"]})
    with restarted.test_client() as other:
        assert other.get("/probe/" + token).json["outcome"] == "success"
    with restarted.app_context():
        db.engine.dispose()


def test_catalog_configuration_and_initial_metrics(app, client):
    assert identify("FakeGPTBot")["identification_state"] == "unknown"
    assert identify("GPTBot/1")["identification_state"] == "declared"
    for variant in VARIANTS:
        assert metric(client, "lab_callback_delay_seconds_count", variant=variant) == 0
    with pytest.raises(ValueError, match="TOKEN_TTL"):
        create_app({"TOKEN_TTL_SECONDS": 0})


def test_only_get_callbacks_and_bounded_labels(app, client):
    token = issue(client)
    for method in ("HEAD", "OPTIONS", "POST", "TRACE"):
        response = client.open("/probe/" + token, method=method)
        assert response.status_code == 405
    assert client.get("/private-arbitrary-path?secret=private-query").status_code == 404
    assert client.get("/probe/" + token).json["outcome"] == "success"
    metric_text = client.get("/metrics").text
    for private in (token, "private-arbitrary-path", "private-query", "127.0.0.1"):
        assert private not in metric_text
    with app.app_context():
        heads = list(db.session.scalars(select(Event).where(Event.method == "HEAD")))
        assert heads[0].response_bytes == 0
    events = client.get("/api/events").json["events"]
    assert all("secret" not in str(row) for row in events)


def test_independent_factories_use_context_bound_sessions(tmp_path):
    apps = [
        create_app({"TESTING": True, "DB_PATH": str(tmp_path / f"{number}.sqlite3")})
        for number in range(2)
    ]
    try:
        first, second = [application.test_client() for application in apps]
        token = issue(first)
        assert second.get("/probe/" + token).json["outcome"] == "unknown_token"
        assert second.get("/api/summary").json["experiments"] == []
        assert first.get("/probe/" + token).json["outcome"] == "success"
    finally:
        for application in apps:
            with application.app_context():
                db.session.remove()
                db.engine.dispose()
