"""Deterministic HTTP client, NOT an AI agent. Run outside Kubernetes."""

import argparse
import json
import re
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(base, ua, scenario="summary-v1"):
    if scenario not in ("summary-v1", "docs-v1"):
        raise ValueError("unknown scenario")
    parsed = urlsplit(base)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("", "/")
        or parsed.username is not None
        or parsed.password is not None
        or any(c.isspace() for c in base)
        or "\\" in base
    ):
        raise ValueError("base must be an HTTP(S) origin")
    parsed.port  # Validate malformed ports before opening a connection.
    base = base.rstrip("/")

    def get(path, expected=200):
        try:
            response = urlopen(Request(base + path, headers={"User-Agent": ua}), timeout=15)
        except HTTPError as exc:
            response = exc
        with response:
            text = response.read().decode()
            require(
                response.status == expected,
                f"{path}: expected HTTP {expected}, got {response.status}",
            )
            return text

    def page(variant):
        if scenario == "summary-v1":
            return get("/experiment/" + variant)
        entry = get("/docs/" + variant)
        require('href="/docs/' + variant + '/installation"' in entry, "Missing installation link")
        require("/compatibility/" not in entry, "Entry page exposes a verification")
        return get("/docs/" + variant + "/installation")

    prefix = "/compatibility/" if scenario == "docs-v1" else "/probe/"
    control = page("control")
    require(prefix not in control, "Control page unexpectedly exposes a callback")
    for variant in ("link", "instruction", "transform"):
        content = page(variant)
        if variant == "transform":
            # Test fixture reads experiment metadata, independently of any LLM.
            token_match = re.search(re.escape(prefix) + r"([A-Za-z0-9_-]{32})/reverse/", content)
            challenge_match = re.search(
                r"(?:Challenge: |código temporário )<code>([a-f0-9]+)</code>", content
            )
            require(
                token_match is not None and challenge_match is not None,
                "Transform page is missing challenge metadata",
            )
            token = token_match.group(1)
            challenge = challenge_match.group(1)
            path = prefix + token + "/reverse/" + challenge[::-1]
            wrong = json.loads(get(prefix + token + "/reverse/wrong", 422))
            require(wrong.get("outcome") == "wrong_answer", "Incorrect answer was not rejected")
        else:
            match = re.search(re.escape(prefix) + r"[A-Za-z0-9_-]{32}", content)
            require(match is not None, f"{variant} page is missing a callback")
            path = match.group(0)
        require(
            json.loads(get(path)).get("outcome") == "success",
            f"{variant}: first callback did not succeed",
        )
        require(
            json.loads(get(path)).get("outcome") == "repeat",
            f"{variant}: replay was not identified",
        )
    summary = json.loads(get("/api/summary"))
    metrics = get("/metrics")
    for name in (
        "lab_experiment_exposures_total",
        "lab_challenges_returned_total",
        "lab_callback_attempts_total",
        "lab_callback_delay_seconds_count",
    ):
        require(name in metrics, f"Missing metric: {name}")
    print(
        json.dumps(
            {"result": "PASS", "client": "deterministic_script_not_ai", "summary": summary},
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="http://127.0.0.1:18080")
    parser.add_argument("--user-agent", default="LabDeterministicClient/1.0")
    parser.add_argument("--scenario", choices=("summary-v1", "docs-v1"), default="summary-v1")
    args = parser.parse_args()
    run(args.base, args.user_agent, args.scenario)
