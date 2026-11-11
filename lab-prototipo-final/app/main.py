"""Production entrypoint: one Gunicorn worker with concurrent request threads."""

import os
import sys


def main() -> None:
    # Gunicorn owns HTTP parsing and serving; no application-specific HTTP server.
    os.execv(
        sys.executable,
        [
            sys.executable,
            "-m",
            "gunicorn",
            "--bind",
            os.environ.get("BIND_HOST", "127.0.0.1") + ":" + os.environ.get("PORT", "8080"),
            "--workers",
            "1",
            "--threads",
            "8",
            "--access-logfile",
            "/dev/null",
            "app:create_app()",
        ],
    )


if __name__ == "__main__":
    main()
