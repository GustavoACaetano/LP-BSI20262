"""Check scrapes and provisioned dashboard queries, without rendering the UI."""

import argparse
import json
from urllib.parse import urlencode

import httpx


def _defaut_get(url):
    with httpx.Client(timeout=15, trust_env=False, follow_redirects=False) as client:
        response = client.get(url)
        response.raise_for_status()
        return response.json()


def check(prometheus, grafana, get=None):  # type: ignore

    if get is None:

        def get(url):
            with httpx.Client(timeout=15, trust_env=False, follow_redirects=False) as client:
                response = client.get(url)
                response.raise_for_status()
                return response.json()

    def require(condition, message):
        if not condition:
            raise RuntimeError(message)

    targets = get(prometheus + "/api/v1/targets")["data"]["activeTargets"]
    for job in ("trap", "cilium-agent", "prometheus"):
        matching = [t for t in targets if t["labels"]["job"] == job]
        require(bool(matching), f"No active targets found for job {job}")
        require(
            all(t["health"] == "up" for t in matching),
            f"Targets are not up for job {job}: {matching}",
        )

    dashboard = get(grafana + "/api/dashboards/uid/agent-trap-lab")["dashboard"]
    panels = dashboard.get("panels", [])
    require(bool(panels), "Dashboard contains no panels")
    query_targets = [
        (panel, target)
        for panel in panels
        for target in panel.get("targets", [])
        if target.get("expr")
    ]
    require(bool(query_targets), "Dashboard contains no query expressions")
    results = []
    for panel, target in query_targets:
        expr = target["expr"].replace("$__rate_interval", "1m")
        response = get(prometheus + "/api/v1/query?" + urlencode({"query": expr}))
        require(
            response.get("status") == "success",
            f"Prometheus query failed for panel {panel.get('id')}: {response}",
        )
        results.append({"panel": panel["id"], "series": len(response["data"]["result"])})
    return {
        "result": "PASS",
        "targets_up": sum(t["health"] == "up" for t in targets),
        "panels": len(panels),
        "queries": results,
        "scope": "APIs; visual rendering not checked",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prometheus", default="http://127.0.0.1:19090")
    parser.add_argument("--grafana", default="http://127.0.0.1:13000")
    args = parser.parse_args()
    print(json.dumps(check(args.prometheus.rstrip("/"), args.grafana.rstrip("/")), indent=2))
