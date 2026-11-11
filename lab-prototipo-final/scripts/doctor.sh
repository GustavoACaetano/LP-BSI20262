#!/usr/bin/env bash
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
mode="${1:-local}"
[[ $# -le 1 && ( "$mode" == local || "$mode" == cluster ) ]] || {
  echo "Uso: $0 [local|cluster]" >&2; exit 2
}
if [[ "$mode" == local ]]; then
  require_python "${PYTHON:-$ROOT/.venv/bin/python}"
  echo 'OK: Python e dependências da aplicação disponíveis para make run/test.'
else
  failed=0
  for command in docker kind kubectl helm openssl grep sed flock nohup setsid; do
    require_command "$command" || failed=1
  done
  [[ "$failed" == 0 ]] || exit 1
  require_containerlab
  docker info >/dev/null 2>&1 || {
    echo 'Docker indisponível para este usuário; confira o daemon e a permissão do socket.' >&2
    exit 1
  }
  if [[ -e "$LAB_KUBECONFIG" ]]; then
    require_cluster
    lab_kubectl cluster-info >/dev/null
    echo 'OK: cluster dedicado responde com o kubeconfig isolado.'
  else
    clusters="$(kind get clusters)" || {
      echo 'Não foi possível listar clusters kind; confira o acesso ao Docker.' >&2
      exit 1
    }
    if printf '%s\n' "$clusters" | grep -Fxq -- agent-trap-lab; then
      echo 'Cluster agent-trap-lab existe sem kubeconfig isolado; make up recusará adotá-lo.' >&2
      exit 1
    fi
    echo 'OK: ferramentas e Docker disponíveis; cluster ainda não criado (make up).'
  fi
  "$ROOT/scripts/topology.sh" check
  echo 'OK: containerlab disponível; Hubble CLI é necessário para make observe.'
fi
