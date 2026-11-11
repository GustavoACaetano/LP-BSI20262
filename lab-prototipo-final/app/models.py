"""Normalized v2 schema. No legacy event payloads or schema migration."""

from sqlalchemy import Boolean, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .database import db


class Challenge(db.Model):
    __tablename__ = "challenges"

    token: Mapped[str] = mapped_column(String(32), primary_key=True)
    variant: Mapped[str] = mapped_column(String(16), index=True)
    challenge: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[float] = mapped_column(Float)
    expires_at: Mapped[float] = mapped_column(Float)
    provider: Mapped[str] = mapped_column(String(16))
    first_return: Mapped[float | None] = mapped_column(Float)
    valid_returns: Mapped[int] = mapped_column(Integer, default=0)


class Event(db.Model):
    __tablename__ = "events"
    __table_args__ = {"sqlite_autoincrement": True}

    sequence: Mapped[int] = mapped_column(Integer, primary_key=True)
    timestamp: Mapped[float] = mapped_column(Float)
    method: Mapped[str] = mapped_column(String(32))
    route: Mapped[str] = mapped_column(String(64), index=True)
    direction: Mapped[str] = mapped_column(String(16))
    user_agent: Mapped[str] = mapped_column(Text)
    client_ip: Mapped[str | None] = mapped_column(String(64))
    provider: Mapped[str] = mapped_column(String(16))
    category: Mapped[str] = mapped_column(String(24))
    identification_state: Mapped[str] = mapped_column(String(16))
    status: Mapped[int] = mapped_column(Integer)
    duration_seconds: Mapped[float] = mapped_column(Float)
    response_bytes: Mapped[int] = mapped_column(Integer)
    variant: Mapped[str | None] = mapped_column(String(16))
    token: Mapped[str | None] = mapped_column(String(32))
    outcome: Mapped[str | None] = mapped_column(String(24))
    first_valid_return: Mapped[bool] = mapped_column(Boolean, default=False)
    repeat: Mapped[bool] = mapped_column(Boolean, default=False)
    delay_seconds: Mapped[float | None] = mapped_column(Float)
    valid_returns: Mapped[int | None] = mapped_column(Integer)

    def as_dict(self) -> dict[str, object]:
        return {column.name: getattr(self, column.name) for column in self.__table__.columns}
