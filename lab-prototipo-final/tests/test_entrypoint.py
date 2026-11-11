"""Local serving stays private; containers opt into their network interface."""

import pytest

from app.main import main


@pytest.mark.parametrize("host", [None, "0.0.0.0"])
def test_gunicorn_bind_is_explicit(monkeypatch, host):
    monkeypatch.delenv("BIND_HOST", raising=False)
    monkeypatch.setenv("PORT", "8090")
    if host:
        monkeypatch.setenv("BIND_HOST", host)
    calls = []
    monkeypatch.setattr("app.main.os.execv", lambda executable, args: calls.append(args))
    main()
    args = calls[0]
    assert args[args.index("--bind") + 1] == f"{host or '127.0.0.1'}:8090"
