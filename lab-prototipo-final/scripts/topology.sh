#!/usr/bin/env bash
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
TOPO="$ROOT/infra/clients.clab.yaml"
action="${1:-}"
[[ $# == 1 && "$action" =~ ^(up|test|down|status|check)$ ]] || {
  echo "Uso: $0 {up|test|down|status|check}" >&2; exit 2;
}
require_docker
clients=(clab-agent-trap-clients-client clab-agent-trap-clients-reference)
# Never adopt/delete same-name containers created from another checkout.
check_ownership() {
  local client owner
  for client in "${clients[@]}"; do
    if docker inspect "$client" >/dev/null 2>&1; then
      owner="$(docker inspect --format '{{index .Config.Labels "clab-topo-file"}}' "$client")"
      [[ "$owner" == "$TOPO" ]] || {
        echo "Cliente $client pertence a outra topologia; operação recusada." >&2; return 1;
      }
    fi
  done
}
case "$action" in
  status)
    for client in "${clients[@]}"; do
      if ! docker inspect --format '{{.Name}}: {{.State.Status}}' "$client"; then
        echo "$client: ausente (make up)"
      fi
    done
    exit 0 ;;
esac
check_ownership
[[ "$action" != check ]] || exit 0
if [[ "$action" == up || "$action" == down ]]; then require_containerlab; fi
case "$action" in
  up)
    require_cluster
    docker network inspect kind >/dev/null
    docker inspect agent-trap-lab-control-plane >/dev/null
    docker image inspect agent-trap-lab:local >/dev/null
    # Existing nodes from this topology are reused, never silently redeployed.
    present=0
    for client in "${clients[@]}"; do
      if docker inspect "$client" >/dev/null 2>&1; then ((present+=1)); fi
    done
    if [[ "$present" == 0 ]]; then
      lab_containerlab deploy --topo "$TOPO"
    elif [[ "$present" != 2 ]]; then
      echo 'Topologia incompleta; execute make down e make up.' >&2; exit 1
    else
      for client in "${clients[@]}"; do
        [[ "$(docker inspect --format '{{.State.Running}}' "$client")" == true ]] || {
          echo 'Cliente parado; execute make down e make up.' >&2; exit 1;
        }
      done
    fi ;;
  test)
    require_cluster
    ip="$(docker inspect --format '{{with index .NetworkSettings.Networks "kind"}}{{.IPAddress}}{{end}}' agent-trap-lab-control-plane)"
    [[ -n "$ip" ]] || { echo 'Node sem IP kind; execute make up.' >&2; exit 1; }
    for client in "${clients[@]}"; do
      [[ "$(docker inspect --format '{{.State.Running}}' "$client")" == true ]] || {
        echo "$client indisponível; execute make up." >&2; exit 1;
      }
    done
    docker exec "${clients[0]}" python /smoke.py --base "http://$ip:30080" --user-agent 'LabContainerlabClient/1.0'
    docker exec "${clients[1]}" python /smoke.py --base "http://$ip:30080" --user-agent 'GPTBot/1.0' ;;
  down)
    present=0
    for client in "${clients[@]}"; do
      if docker inspect "$client" >/dev/null 2>&1; then present=1; fi
    done
    if [[ "$present" == 1 ]]; then lab_containerlab destroy --topo "$TOPO" --keep-mgmt-net; fi ;;
esac
