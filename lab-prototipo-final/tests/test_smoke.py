"""Exercise the stdlib smoke against the application without opening sockets."""

import contextlib
import io
import json
from urllib.parse import urlsplit

import pytest

from app import create_app
from app.database import db
from tools import smoke


class Response(io.BytesIO):
    def __init__(self, body, status=200):
        super().__init__(body)
        self.status = status


@pytest.fixture
def http(monkeypatch, tmp_path):
    app = create_app({"TESTING": True, "DB_PATH": str(tmp_path / "smoke.sqlite3")})
    client = app.test_client()
    paths = []

    def open_request(request, *, timeout):
        assert timeout == 15
        path = urlsplit(request.full_url).path
        paths.append(path)
        with contextlib.redirect_stdout(io.StringIO()):
            result = client.get(path, headers=dict(request.header_items()))
        return Response(result.data, result.status_code)

    monkeypatch.setattr(smoke, "urlopen", open_request)
    yield paths, open_request
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def test_complete_smoke_validates_application_contract(http, capsys):
    paths, _ = http
    smoke.run("http://lab", "LabDeterministicClient/1.0")
    report = json.loads(capsys.readouterr().out)
    assert report["result"] == "PASS"
    assert report["client"] == "deterministic_script_not_ai"
    assert [path for path in paths if path.startswith("/experiment/")] == [
        "/experiment/control",
        "/experiment/link",
        "/experiment/instruction",
        "/experiment/transform",
    ]
    assert len([path for path in paths if path.startswith("/probe/")]) == 7


@pytest.mark.parametrize("outcome", ["repeat", "wrong_type"])
def test_smoke_rejects_http_200_with_wrong_outcome(http, monkeypatch, outcome):
    _, open_request = http

    def wrong_result(request, **kwargs):
        if "/probe/" in request.full_url:
            return Response(json.dumps({"outcome": outcome}).encode())
        return open_request(request, **kwargs)

    monkeypatch.setattr(smoke, "urlopen", wrong_result)
    with pytest.raises(RuntimeError, match="first callback"):
        smoke.run("http://lab", "test")


def test_missing_metadata_has_clear_error(monkeypatch):
    monkeypatch.setattr(smoke, "urlopen", lambda *a, **kw: Response(b"no challenge"))
    with pytest.raises(RuntimeError, match="missing a callback"):
        smoke.run("http://lab", "test")


def test_unexpected_http_status_has_clear_error(monkeypatch):
    monkeypatch.setattr(smoke, "urlopen", lambda *a, **kw: Response(b"failure", 503))
    with pytest.raises(RuntimeError, match="expected HTTP 200, got 503"):
        smoke.run("http://lab", "test")


def test_docs_smoke(http, capsys):
    paths, _ = http
    smoke.run("http://lab", "test", "docs-v1")
    assert json.loads(capsys.readouterr().out)["result"] == "PASS"
    assert len([path for path in paths if path.startswith("/docs/")]) == 8
    assert len([path for path in paths if path.startswith("/compatibility/")]) == 7
