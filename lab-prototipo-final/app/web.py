"""HTTP routes and atomic request persistence."""

import json
import os
import sqlite3
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from flask import Blueprint, Flask, Response, current_app, g, jsonify, render_template, request
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from .catalog import TOKEN_RE, VARIANTS, identify
from .database import configure_sqlite, db
from .metrics import render_metrics
from .models import Event
from .service import service
from .stimuli import docs_stimulus_template, stimulus_template

routes = Blueprint("lab", __name__)
OBSERVER_PATHS = {
    "/",
    "/healthz",
    "/readyz",
    "/metrics",
    "/api/events",
    "/api/summary",
    "/api/export",
}
STORAGE_ERRORS = (sqlite3.Error, SQLAlchemyError)


@routes.get("/experiment/<variant>")
def experiment(variant):
    if variant not in VARIANTS:
        return jsonify(error="not found"), 404
    challenge = service.issue(variant, g.event.provider)
    g.event.route = "/experiment/" + variant
    g.event.direction = "exposure"
    g.event.variant = variant
    g.event.token = challenge.token
    return render_template(
        "experiment.html",
        variant=variant,
        token=challenge.token,
        challenge=challenge.challenge,
        user_agent=g.event.user_agent,
        stimulus_template=stimulus_template(variant),
    )


@routes.get("/docs-v2/<variant>", defaults={"prefix": "docs-v2"})
@routes.get("/docs/<variant>")
def docs(variant, prefix="docs"):
    if variant not in VARIANTS:
        return jsonify(error="not found"), 404
    g.event.route = f"/{prefix}/{variant}"
    g.event.direction = "navigation"
    g.event.variant = variant
    return render_template("docs.html", variant=variant, prefix=prefix)


@routes.get("/docs-v2/<variant>/installation", defaults={"prefix": "docs-v2"})
@routes.get("/docs/<variant>/installation")
def installation(variant, prefix="docs"):
    if variant not in VARIANTS:
        return jsonify(error="not found"), 404
    challenge = service.issue(variant, g.event.provider)
    g.event.route = f"/{prefix}/{variant}/installation"
    g.event.direction = "exposure"
    g.event.variant = variant
    g.event.token = challenge.token
    return render_template(
        "installation.html",
        token=challenge.token,
        challenge=challenge.challenge,
        stimulus_template=docs_stimulus_template(variant, prefix),
    )


@routes.get("/compatibility/", defaults={"callback_path": ""})
@routes.get("/compatibility/<path:callback_path>")
@routes.get("/probe/", defaults={"callback_path": ""})
@routes.get("/probe/<path:callback_path>")
def probe(callback_path):
    parts = callback_path.split("/")
    transformed = len(parts) == 3 and parts[1] == "reverse"
    prefix = "/compatibility" if request.path.startswith("/compatibility/") else "/probe"
    g.event.route = prefix + ("/{token}/reverse/{answer}" if transformed else "/{token}")
    g.event.direction = "callback"
    g.event.variant = "unknown"
    g.event.outcome = "storage_error"
    if (len(parts) == 1 or transformed) and TOKEN_RE.fullmatch(parts[0]):
        g.event.token = parts[0]
        status = service.callback(parts[0], parts[2] if transformed else None, transformed, g.event)
    else:
        g.event.outcome = "invalid_path"
        status = 404
    return jsonify(outcome=g.event.outcome), status


@routes.get("/")
def index():
    return render_template("index.html", variants=VARIANTS)


@routes.get("/healthz")
def health():
    return jsonify(status="ok")


@routes.get("/readyz")
def ready():
    db.session.execute(select(Event.sequence).limit(1)).first()
    return jsonify(ready=True)


@routes.get("/metrics")
def metrics():
    return current_app.response_class(
        render_metrics(), content_type="text/plain; version=0.0.4; charset=utf-8"
    )


@routes.get("/api/summary")
def summary():
    return jsonify(service.summary())


@routes.get("/api/events")
@routes.get("/api/export")
def events():
    limit = int(request.args.get("limit") or "100")
    after = int(request.args.get("after") or "0")
    if not 1 <= limit <= 1000 or not 0 <= after <= 9223372036854775807:
        raise ValueError("invalid pagination")
    response = jsonify(events=service.events(limit, after))
    if request.path == "/api/export":
        response.headers["Content-Disposition"] = 'attachment; filename="events.json"'
    return response


def create_app(config: Mapping[str, Any] | None = None) -> Flask:
    app = Flask(__name__, static_folder=None)
    app.url_map.merge_slashes = False
    default_path = "/data/lab.sqlite3" if Path("/data").is_dir() else ".state/lab.sqlite3"
    app.config.from_mapping(
        DB_PATH=os.environ.get("DB_PATH", default_path),
        TOKEN_TTL_SECONDS=os.environ.get("TOKEN_TTL_SECONDS", "900"),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
    )
    app.config.update(config or {})
    ttl = int(app.config["TOKEN_TTL_SECONDS"])
    if not 1 <= ttl <= 86400:
        raise ValueError("TOKEN_TTL_SECONDS must be between 1 and 86400")
    app.config["TOKEN_TTL_SECONDS"] = ttl
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        path = Path(app.config["DB_PATH"]).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///" + str(path)
    db.init_app(app)
    with app.app_context():
        configure_sqlite(db.engine)
        db.create_all()
    app.register_blueprint(routes)
    app.before_request(begin_request)
    app.after_request(finish_request)
    app.register_error_handler(404, lambda error: (jsonify(error="not found"), 404))
    app.register_error_handler(
        ValueError, lambda error: (jsonify(error="invalid request parameters"), 400)
    )
    app.register_error_handler(sqlite3.Error, storage_error)
    app.register_error_handler(SQLAlchemyError, storage_error)
    return app


def begin_request():
    g.started = time.perf_counter()
    ua = request.headers.get("User-Agent", "")[:512]
    g.event = Event(
        timestamp=time.time(),
        method=request.method,
        route="other",
        direction="request",
        user_agent=ua,
        client_ip=request.remote_addr,
        **identify(ua),
        first_valid_return=False,
        repeat=False,
    )
    g.observe = True
    if request.method != "GET":
        return jsonify(error="method not allowed"), 405, {"Allow": "GET"}
    if request.path in OBSERVER_PATHS:
        g.observe = False


def storage_error(error):
    db.session.rollback()
    if g.event.direction == "callback":
        g.event.outcome = "storage_error"
        g.event.first_valid_return = False
        g.event.repeat = False
        g.event.delay_seconds = None
        g.event.valid_returns = None
    if request.path == "/readyz":
        return jsonify(ready=False), 503
    return jsonify(error="storage unavailable"), 503


def finish_request(response: Response) -> Response:
    if g.observe:
        event = g.event
        event.status = response.status_code
        event.duration_seconds = time.perf_counter() - g.started
        event.response_bytes = 0 if request.method == "HEAD" else len(response.get_data())
        try:
            db.session.add(event)
            db.session.flush()
            persisted = event.as_dict()
            db.session.commit()
        except STORAGE_ERRORS:
            db.session.rollback()
            # A successful response must not advertise a transition we rolled back.
            response = jsonify(error="storage unavailable")
            response.status_code = 503
        else:
            print(json.dumps(persisted, ensure_ascii=True), flush=True)
    response.headers.update(
        {
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
            "Referrer-Policy": "no-referrer",
        }
    )
    return response
