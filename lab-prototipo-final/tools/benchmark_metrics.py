"""Measure SQL metric aggregation with synthetic rows in a disposable database."""

import argparse
import json
import tempfile
import tracemalloc
from pathlib import Path
from time import perf_counter

from sqlalchemy import insert

from app import create_app
from app.database import db
from app.metrics import render_metrics
from app.models import Event


def benchmark(sizes: list[int]) -> list[dict[str, int | float]]:
    results = []
    with tempfile.TemporaryDirectory(prefix="lab-metrics-") as directory:
        app = create_app({"DB_PATH": str(Path(directory) / "lab.sqlite3")})
        with app.app_context():
            row = {
                "timestamp": 1000,
                "method": "GET",
                "route": "/experiment/link",
                "direction": "exposure",
                "user_agent": "Benchmark/1.0",
                "provider": "unknown",
                "category": "unknown",
                "identification_state": "unknown",
                "status": 200,
                "duration_seconds": 0.01,
                "response_bytes": 100,
                "variant": "link",
                "first_valid_return": False,
                "repeat": False,
            }
            previous = 0
            for total in sorted(set(sizes)):
                for start in range(previous, total, 1000):
                    db.session.execute(insert(Event), [row] * min(1000, total - start))
                db.session.commit()
                render_metrics()  # Warm SQL compilation and the connection pool.
                tracemalloc.start()
                started = perf_counter()
                text = render_metrics()
                seconds = perf_counter() - started
                _, peak = tracemalloc.get_traced_memory()
                tracemalloc.stop()
                results.append(
                    {
                        "events": total,
                        "seconds": round(seconds, 4),
                        "python_peak_bytes": peak,
                        "metric_text_bytes": len(text.encode()),
                    }
                )
                previous = total
            db.session.remove()
            db.engine.dispose()
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1000, 30000])
    args = parser.parse_args()
    if any(size < 1 for size in args.sizes):
        parser.error("sizes must be positive")
    print(
        json.dumps(
            {
                "scope": "SQL aggregation, temporary SQLite; not a load test",
                "results": benchmark(args.sizes),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
