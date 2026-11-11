#!/usr/bin/env bash
# Managed port-forwards: PID + Linux process start time + command digest.
set -Eeuo pipefail
# Keep background children out of job-control groups: setsid can then exec in
# place, so $! remains the kubectl PID rather than a short-lived wrapper PID.
set +m
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
action="${1:-}"
[[ $# == 1 && "$action" =~ ^(up|down|status)$ ]] || {
  echo "Uso: $0 {up|down|status}" >&2; exit 2;
}
names=(grafana prometheus hubble-ui hubble)
namespaces=(agent-trap-lab agent-trap-lab kube-system kube-system)
services=(grafana prometheus hubble-ui hubble-relay)
ports=(13000:3000 19090:9090 18081:80 4245:80)
access="$STATE/access"
# Reading status/down without stored state must not create state.
if [[ "$action" == status ]]; then
  echo 'Aplicação: http://127.0.0.1:18080 via NodePort kind (após make up).'
fi
if [[ ! -d "$access" && "$action" != up ]]; then
  echo 'Interfaces: paradas (make interfaces).'; exit 0
fi
if [[ "$action" == up ]]; then
  require_cluster
  require_command nohup
  require_command setsid
  mkdir -p "$access"
  chmod 700 "$access"
fi
require_command flock
exec 9>"$access/lock"
flock -x 9
identity() {
  local pid="$1"
  [[ "$pid" =~ ^[0-9]+$ && -r "/proc/$pid/stat" && -r "/proc/$pid/cmdline" ]] || return 1
  # The process may exit between the readability check and either read.
  local start digest
  start="$(awk '{print $22}' "/proc/$pid/stat" 2>/dev/null)" || return 1
  digest="$(sha256sum "/proc/$pid/cmdline" 2>/dev/null)" || return 1
  printf '%s %s\n' "$start" "${digest%% *}"
}
owned() {
  local name="$1" pid start digest current
  [[ -f "$access/$name.pid" ]] || return 1
  read -r pid start digest <"$access/$name.pid" || return 1
  current="$(identity "$pid")" || return 1
  [[ "$current" == "$start $digest" ]] || return 1
  # Reject a record pointing to any process other than this lab's port-forward.
  local command
  command="$(tr '\0' ' ' 2>/dev/null <"/proc/$pid/cmdline")" || return 1
  [[ "$command" == *"--kubeconfig $LAB_KUBECONFIG "* && "$command" == *' port-forward --address=127.0.0.1 '* ]]
}
if [[ "$action" == status ]]; then
  for i in "${!names[@]}"; do
    if owned "${names[$i]}"; then state=ativo; else state=parado; fi
    echo "${names[$i]}: $state (127.0.0.1:${ports[$i]%:*})"
  done
  exit 0
fi
if [[ "$action" == down ]]; then
  for name in "${names[@]}"; do
    if owned "$name"; then
      read -r pid _ <"$access/$name.pid"
      kill -TERM "$pid" 2>/dev/null || true
      for ((attempt=0; attempt<30; attempt++)); do
        if ! owned "$name"; then break; fi
        sleep 0.1
      done
      if owned "$name"; then
        echo "Acesso $name ainda encerrando; repita make interfaces ACTION=down." >&2
        exit 1
      fi
    fi
    rm -f "$access/$name.pid"
  done
  echo 'Interfaces gerenciadas encerradas.'
  exit 0
fi
# Check all new bindings before starting any forward. Never terminate a port owner.
for i in "${!names[@]}"; do
  if owned "${names[$i]}"; then continue; fi
  port="${ports[$i]%:*}"
  if (echo >/dev/tcp/127.0.0.1/"$port") >/dev/null 2>&1; then
    echo "Porta $port já ocupada; examine o processo existente antes de make interfaces." >&2
    exit 1
  fi
done
for i in "${!names[@]}"; do
  name="${names[$i]}"
  if owned "$name"; then continue; fi
  log="$access/$name.log"
  setsid nohup kubectl --kubeconfig "$LAB_KUBECONFIG" -n "${namespaces[$i]}" \
    port-forward --address=127.0.0.1 "svc/${services[$i]}" "${ports[$i]}" >"$log" 2>&1 </dev/null 9>&- &
  pid=$!
  ready=0
  for ((attempt=0; attempt<50; attempt++)); do
    if ! kill -0 "$pid" 2>/dev/null; then break; fi
    if grep -q 'Forwarding from 127.0.0.1:' "$log"; then ready=1; break; fi
    sleep 0.1
  done
  if [[ "$ready" != 1 ]]; then
    kill -TERM "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    echo "Falha no acesso $name; consulte $log. Interfaces anteriores continuam disponíveis." >&2
    exit 1
  fi
  printf '%s %s\n' "$pid" "$(identity "$pid")" >"$access/$name.pid"
done
flock -u 9
"$ROOT/scripts/access.sh" status 9>&-
