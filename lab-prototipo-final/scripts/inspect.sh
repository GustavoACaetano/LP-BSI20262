#!/usr/bin/env bash
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
[[ $# == 1 && "$1" =~ ^(status|logs)$ ]] || {
  echo "Uso: $0 {status|logs}" >&2; exit 2;
}
if [[ "$1" == logs ]]; then
  require_cluster
  lab_kubectl -n agent-trap-lab logs deployment/trap --tail=100
else
  failed=0
  if require_cluster; then
    lab_kubectl -n agent-trap-lab get deployments,pods,services,pvc || failed=1
    lab_kubectl -n kube-system get pods -l k8s-app=cilium || failed=1
  else failed=1; fi
  "$ROOT/scripts/topology.sh" status || failed=1
  "$ROOT/scripts/access.sh" status || failed=1
  exit "$failed"
fi
