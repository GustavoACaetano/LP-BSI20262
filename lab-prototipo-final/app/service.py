"""Experiment transitions using the current Flask context's ORM session.

Writes remain pending until the HTTP boundary adds the Event and commits both.
Read snapshots use a real SQLite BEGIN, including with legacy sqlite3 drivers.
"""

import secrets
import time
from collections.abc import Iterator
from contextlib import contextmanager

from flask import current_app
from sqlalchemy import case, func, select

from .catalog import CATALOG_VERSION
from .database import db
from .models import Challenge, Event


@contextmanager
def read_snapshot() -> Iterator[None]:
    try:
        db.session.connection().exec_driver_sql("BEGIN")
        yield
    finally:
        db.session.rollback()


class ExperimentService:
    def issue(self, variant: str, provider: str) -> Challenge:
        now = time.time()
        challenge = Challenge(
            token=secrets.token_urlsafe(24),
            variant=variant,
            challenge=secrets.token_hex(12),
            created_at=now,
            expires_at=now + current_app.config["TOKEN_TTL_SECONDS"],
            provider=provider,
            valid_returns=0,
        )
        db.session.add(challenge)
        return challenge

    def callback(self, token: str, answer: str | None, transformed: bool, event: Event) -> int:
        # Acquire the writer lock before reading first_return. Each Flask request
        # owns a separate session; concurrent valid returns serialize here.
        db.session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        challenge = db.session.get(Challenge, token)
        if challenge is None:
            event.outcome = "unknown_token"
            return 404
        now = time.time()
        event.variant = challenge.variant
        event.valid_returns = challenge.valid_returns
        if now >= challenge.expires_at:
            event.outcome = "expired"
            return 410
        if challenge.variant == "control" or transformed != (challenge.variant == "transform"):
            event.outcome = "wrong_type"
            return 422
        if transformed and answer != challenge.challenge[::-1]:
            event.outcome = "wrong_answer"
            return 422
        first = challenge.first_return is None
        event.outcome = "success" if first else "repeat"
        event.first_valid_return = first
        event.repeat = not first
        if first:
            challenge.first_return = now
            event.delay_seconds = max(0.0, now - challenge.created_at)
        challenge.valid_returns += 1
        event.valid_returns = challenge.valid_returns
        return 200

    def exposures(self) -> list[dict[str, object]]:
        rows = db.session.execute(
            select(
                Challenge.variant,
                Challenge.provider,
                func.count().label("exposures"),
                func.sum(case((Challenge.first_return.is_not(None), 1), else_=0)).label("returned"),
            ).group_by(Challenge.variant, Challenge.provider)
        )
        return [dict(row._mapping) for row in rows]

    def summary(self) -> dict[str, object]:
        with read_snapshot():
            return {
                "catalog_version": CATALOG_VERSION,
                "identification": "User-Agent declaration only",
                "events": db.session.scalar(select(func.count()).select_from(Event)),
                "experiments": self.exposures(),
            }

    def events(self, limit: int, after: int) -> list[dict[str, object]]:
        return [
            row.as_dict()
            for row in db.session.scalars(
                select(Event).where(Event.sequence > after).order_by(Event.sequence).limit(limit)
            )
        ]


service = ExperimentService()
