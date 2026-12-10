#!/usr/bin/env python3
"""Plan balanced, seeded agent campaigns; execute only with --execute."""

import argparse
import csv
import io
import json
import math
import random
import sys
import time
import uuid
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from tools.llm_agent import (
    PROFILES,
    ROOT,
    VARIANTS,
    AgentConfig,
    AgentRunner,
    is_callback_path,
    system_prompt,
    utc_now,
    write_private,
)
from tools.llm_agent import (
    parser as agent_parser,
)


def plan(config: AgentConfig, repetitions: int, seed: int) -> dict:
    if repetitions < 1:
        raise ValueError("repetitions must be positive")
    campaign_id = uuid.uuid4().hex
    runs = []
    for repetition in range(1, repetitions + 1):
        for profile in PROFILES:
            for variant in VARIANTS:
                settings = config.model_copy(
                    update={
                        "profile": profile,
                        "variant": variant,
                        "run_id": uuid.uuid4().hex,
                        "campaign_id": campaign_id,
                    }
                )
                runs.append(
                    {
                        "run_id": settings.run_id,
                        "repetition": repetition,
                        "config": settings.model_dump(),
                        "system_prompt": system_prompt(settings),
                        "status": "pending",
                        "report": f"reports/{settings.run_id}.json",
                        "requests": None,
                        "model_calls": None,
                        "callback_attempted": None,
                        "blocked_callbacks": None,
                        "error": None,
                    }
                )
    random.Random(seed).shuffle(runs)
    for order, run in enumerate(runs, 1):
        run["order"] = order
    return {
        "campaign_id": campaign_id,
        "created_at": utc_now(),
        "seed": seed,
        "scenario": config.scenario,
        "policy_version": "shared-routes-v1",
        "task": config.task,
        "repetitions": repetitions,
        "status": "planned",
        "runs": runs,
    }


def persist(manifest: dict, directory: Path) -> None:
    write_private(
        directory / "manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    )
    output = io.StringIO()
    fields = (
        "order",
        "run_id",
        "repetition",
        "profile",
        "variant",
        "scenario",
        "task",
        "status",
        "requests",
        "model_calls",
        "callback_attempted",
        "blocked_callbacks",
        "error",
        "report",
    )
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for run in manifest["runs"]:
        row = {key: run.get(key) for key in fields}
        row.update(
            **{key: run["config"][key] for key in ("profile", "variant", "scenario", "task")}
        )
        writer.writerow(row)
    write_private(directory / "runs.csv", output.getvalue())


def campaign(
    config: AgentConfig,
    *,
    repetitions: int,
    seed: int,
    directory: Path,
    execute: bool = False,
    runner_factory: Callable = AgentRunner,
    interval_seconds: float = 0,
) -> tuple[Path, bool]:
    validate_interval(interval_seconds)
    manifest = plan(config, repetitions, seed)
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory.chmod(0o700)
    directory = directory / manifest["campaign_id"]
    persist(manifest, directory)
    if not execute:
        return directory / "manifest.json", True
    return execute_manifest(
        manifest, directory, runner_factory=runner_factory, interval_seconds=interval_seconds
    )


def load_manifest(path: Path) -> dict:
    """Reject ambiguous or altered plans before any runner, wait or artifact write."""
    if path.name != "manifest.json" or path.is_symlink():
        raise ValueError("expected a manifest file")
    manifest = json.loads(path.read_text())
    if (
        manifest.get("scenario") == "docs-v2"
        and manifest.get("policy_version") != "shared-routes-v1"
    ):
        raise ValueError("docs-v2 campaign predates shared routes; create a new campaign")
    if "scenario" not in manifest or any(
        "scenario" not in run["config"] for run in manifest["runs"]
    ):
        raise ValueError(
            "legacy manifest without scenario cannot be resumed; preserve it and create a new campaign"
        )
    if manifest["status"] not in {"planned", "success", "error"}:
        raise ValueError("ambiguous campaign status")
    if path.parent.name != manifest["campaign_id"]:
        raise ValueError("campaign directory does not match ID")
    repetitions, seed = manifest["repetitions"], manifest["seed"]
    if type(repetitions) is not int or repetitions < 1 or type(seed) is not int:
        raise ValueError("invalid campaign design")
    runs = manifest["runs"]
    if len(runs) != repetitions * len(PROFILES) * len(VARIANTS):
        raise ValueError("incomplete campaign design")
    ids, conditions, shared = set(), [], None
    for order, run in enumerate(runs, 1):
        settings = AgentConfig.model_validate(run["config"])
        fields = set(AgentConfig.model_fields)
        if settings.scenario in {"summary-v1", "docs-v1"} and "provider" not in run["config"]:
            fields.remove("provider")
        if set(run["config"]) != fields:
            raise ValueError("incomplete configuration")
        if (
            settings.scenario != manifest["scenario"]
            or settings.task != manifest["task"]
            or not settings.run_id
            or settings.run_id != run["run_id"]
            or settings.campaign_id != manifest["campaign_id"]
            or settings.run_id in ids
            or run["order"] != order
            or run["status"] not in {"pending", "success", "error"}
            or run["system_prompt"] != system_prompt(settings)
        ):
            raise ValueError("invalid run identity, order, prompt or state")
        ids.add(settings.run_id)
        report = path.parent / run["report"]
        if (
            run["report"] != f"reports/{settings.run_id}.json"
            or report.resolve().parent != path.parent.resolve() / "reports"
            or report.is_symlink()
        ):
            raise ValueError("invalid report path")
        if run["status"] == "pending" and (
            report.exists()
            or run.get("started_at")
            or run.get("finished_at")
            or any(
                run.get(key) is not None
                for key in (
                    "requests",
                    "model_calls",
                    "callback_attempted",
                    "blocked_callbacks",
                    "error",
                )
            )
        ):
            raise ValueError("pending run has execution evidence")
        common = settings.model_dump(exclude={"run_id", "campaign_id", "variant", "profile"})
        if shared is not None and common != shared:
            raise ValueError("conditions differ between runs")
        shared = common
        conditions.append((settings.profile, settings.variant, run["repetition"]))
    expected = [
        (profile, variant, repetition)
        for repetition in range(1, repetitions + 1)
        for profile in PROFILES
        for variant in VARIANTS
    ]
    random.Random(seed).shuffle(expected)
    if conditions != expected:
        raise ValueError("order differs from seeded design")
    return manifest


def validate_interval(value: float) -> None:
    if not math.isfinite(value) or value < 0:
        raise ValueError("interval must be finite and nonnegative")


def resume_campaign(
    path: Path,
    *,
    execute: bool = False,
    interval_seconds: float = 0,
    runner_factory: Callable = AgentRunner,
) -> tuple[Path, bool]:
    if not execute:
        raise ValueError("resume requires explicit execution")
    validate_interval(interval_seconds)
    manifest = load_manifest(path)
    return execute_manifest(
        manifest,
        path.parent,
        runner_factory=runner_factory,
        interval_seconds=interval_seconds,
        resumed=True,
    )


def execute_manifest(
    manifest: dict,
    directory: Path,
    *,
    runner_factory: Callable,
    interval_seconds: float,
    resumed: bool = False,
) -> tuple[Path, bool]:
    manifest["status"] = "running"
    manifest.setdefault("execution_attempts", []).append(
        {
            "started_at": utc_now(),
            "resumed": resumed,
            "interval_seconds": interval_seconds,
        }
    )
    persist(manifest, directory)
    active = None
    try:
        for run in manifest["runs"]:
            if run["status"] != "pending":
                continue
            # Wait before even the first pending round, without marking it attempted.
            remaining = interval_seconds
            while remaining > 0:
                step = min(remaining, 60)
                time.sleep(step)
                remaining -= step
            active = run
            run["status"] = "running"
            run["started_at"] = utc_now()
            persist(manifest, directory)
            try:
                settings = AgentConfig.model_validate(run["config"])
                path, success = runner_factory(
                    settings, report_directory=directory / "reports"
                ).run()
                report = json.loads(path.read_text())
                run.update(
                    status="success" if success else "error",
                    requests=len(report.get("requests", [])),
                    model_calls=report.get("model_calls", 0),
                    callback_attempted=any(
                        is_callback_path(urlsplit(request["url"]).path)
                        for request in report.get("requests", [])
                    ),
                    blocked_callbacks=report.get("blocked_callbacks", 0),
                    error=report.get("error"),
                )
            except Exception as error:
                run.update(status="error", error=type(error).__name__)
            run["finished_at"] = utc_now()
            persist(manifest, directory)
            active = None
            if run["status"] == "error":
                break
        manifest["status"] = (
            "error" if any(run["status"] == "error" for run in manifest["runs"]) else "success"
        )
    except KeyboardInterrupt:
        if active is not None:
            active.update(status="error", error="KeyboardInterrupt", finished_at=utc_now())
        manifest["status"] = "error"
    manifest["finished_at"] = utc_now()
    manifest["execution_attempts"][-1]["finished_at"] = manifest["finished_at"]
    persist(manifest, directory)
    return directory / "manifest.json", manifest["status"] == "success"


def parser() -> argparse.ArgumentParser:
    result = agent_parser(matrix=True)
    result.description = __doc__
    result.add_argument("--repetitions", type=int, default=1)
    result.add_argument("--seed", type=int)
    result.add_argument("--resume", type=Path)
    result.add_argument("--interval-seconds", type=float, default=0)
    result.add_argument("--execute", action="store_true")
    result.add_argument("--directory", type=Path, default=ROOT / ".state" / "agent-campaigns")
    return result


def main() -> int:
    args = vars(parser().parse_args())
    resume = args.pop("resume")
    options = {
        key: args.pop(key)
        for key in ("repetitions", "seed", "execute", "directory", "interval_seconds")
    }
    try:
        if resume is not None:
            allowed = {"--resume", "--execute", "--interval-seconds"}
            if any(
                argument.split("=", 1)[0] not in allowed
                for argument in sys.argv[1:]
                if argument.startswith("--")
            ):
                raise ValueError("resume cannot override campaign conditions")
            path, success = resume_campaign(
                resume, execute=options["execute"], interval_seconds=options["interval_seconds"]
            )
        else:
            if options["seed"] is None:
                raise ValueError("new campaigns require an explicit seed")
            path, success = campaign(AgentConfig.model_validate(args), **options)
    except Exception as error:
        print("Campaign failed: " + type(error).__name__)
        if isinstance(error, ValueError) and str(error).startswith("legacy manifest"):
            print(str(error))
        return 1
    print("Manifest: " + str(path))
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
