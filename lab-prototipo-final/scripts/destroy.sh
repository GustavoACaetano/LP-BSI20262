#!/usr/bin/env bash
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
[[ $# == 0 ]] || { echo "Uso: $0 (preserva dados)" >&2; exit 2; }
require_docker
require_command kind
require_containerlab
clusters="$(kind get clusters)"
if printf '%s\n' "$clusters" | grep -Fxq agent-trap-lab; then
  require_cluster
elif [[ -e "$LAB_KUBECONFIG" ]]; then
  require_cluster
fi
"$ROOT/scripts/topology.sh" check
# Validate ownership of every resource before the first mutation.
"$ROOT/scripts/access.sh" down
"$ROOT/scripts/topology.sh" down
if printf '%s\n' "$clusters" | grep -Fxq agent-trap-lab; then
  kind delete cluster --name agent-trap-lab
fi
rm -f "$LAB_KUBECONFIG"
echo 'Clientes e cluster removidos; dados preservados em .state/node-data.'
