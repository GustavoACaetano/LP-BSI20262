"""Bounded SQL aggregates encoded by prometheus-client, in one read snapshot."""

from prometheus_client import CollectorRegistry, generate_latest
from prometheus_client.core import (CounterMetricFamily, GaugeMetricFamily,
                                    HistogramMetricFamily)
from sqlalchemy import case, func, select

from .catalog import BUCKETS, VARIANTS
from .database import db
from .models import Challenge, Event
from .service import read_snapshot, service

HTTP_METHODS = ("GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "TRACE", "CONNECT")


def counter(name, help_text, columns, values, where=None):
    family = CounterMetricFamily(name, help_text, labels=list(columns))
    statement = select(*columns.values(), values).group_by(*columns.values())
    if where is not None:
        statement = statement.where(where)
    for row in db.session.execute(statement):
        family.add_metric([str(value) for value in row[:-1]], row[-1])
    return family


def histogram(name, help_text, label, value, where=None, fixed=()):
    family = HistogramMetricFamily(name, help_text, labels=["variant" if fixed else "route"])
    statement = select(
        label,
        func.count(),
        func.sum(value),
        *(func.sum(case((value <= bound, 1), else_=0)) for bound in BUCKETS),
    ).group_by(label)
    if where is not None:
        statement = statement.where(where)
    rows = {row[0]: row[1:] for row in db.session.execute(statement)}
    for key in sorted(set(rows) | set(fixed)):
        count, total, *counts = rows.get(key, (0, 0.0, *([0] * len(BUCKETS))))
        buckets = [(str(bound), amount) for bound, amount in zip(BUCKETS, counts)]
        family.add_metric([key], [*buckets, ("+Inf", count)], total)
    return family


class SnapshotCollector:
    def __init__(self, families):
        self.families = families

    def collect(self):
        yield from self.families


def render_metrics() -> str:
    # Materialize aggregate results, never historical events or individual delays.
    with read_snapshot():
        exposures = service.exposures()
        families = []
        for name, key in (
            ("lab_experiment_exposures_total", "exposures"),
            ("lab_challenges_returned_total", "returned"),
        ):
            family = CounterMetricFamily(
                name, "Persisted challenges by declared provider.", labels=["provider", "variant"]
            )
            for row in exposures:
                family.add_metric([row["provider"], row["variant"]], row[key])
            families.append(family)
        method = case((Event.method.in_(HTTP_METHODS), Event.method), else_="OTHER")
        families.extend(
            [
                counter(
                    "lab_http_requests_total",
                    "Recorded HTTP requests; observer GETs excluded.",
                    {"method": method, "route": Event.route, "status": Event.status},
                    func.count(),
                ),
                counter(
                    "lab_http_response_bytes_total",
                    "Recorded response body bytes.",
                    {"route": Event.route},
                    func.sum(Event.response_bytes),
                ),
                counter(
                    "lab_user_agent_requests_total",
                    "User-Agent declarations, not authentication.",
                    {
                        "category": Event.category,
                        "identification_state": Event.identification_state,
                        "provider": Event.provider,
                    },
                    func.count(),
                ),
                counter(
                    "lab_callback_attempts_total",
                    "Recorded callback outcomes.",
                    {
                        "outcome": Event.outcome,
                        "provider": Event.provider,
                        "variant": Event.variant,
                    },
                    func.count(),
                    Event.direction == "callback",
                ),
                histogram(
                    "lab_callback_delay_seconds",
                    "Time to first valid callback.",
                    Challenge.variant,
                    func.max(0.0, Challenge.first_return - Challenge.created_at),
                    Challenge.first_return.is_not(None),
                    VARIANTS,
                ),
                histogram(
                    "lab_http_request_duration_seconds",
                    "Recorded HTTP duration.",
                    Event.route,
                    Event.duration_seconds,
                ),
                GaugeMetricFamily(
                    "lab_db_events",
                    "Persisted event count.",
                    value=db.session.scalar(select(func.count()).select_from(Event)),
                ),
                GaugeMetricFamily("lab_db_ready", "Whether SQLite can be read.", value=1),
                GaugeMetricFamily("lab_service_up", "Application scrape availability.", value=1),
            ]
        )
    registry = CollectorRegistry(auto_describe=False)
    registry.register(SnapshotCollector(families))
    return generate_latest(registry).decode("utf-8")
