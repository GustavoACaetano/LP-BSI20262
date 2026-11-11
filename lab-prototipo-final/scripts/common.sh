#!/usr/bin/env bash
# Shared by operational entry points; sourcing this file does not change state.
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
STATE="$ROOT/.state"
LAB_KUBECONFIG="$STATE/kubeconfig"
export PATH="$STATE/bin:$PATH"

require_command() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Comando obrigatório ausente: $1. Consulte make help e make tools." >&2
    return 1
  }
}

require_python() {
  command -v "$1" >/dev/null 2>&1 || {
    echo "Python indisponível: $1. Execute make setup ou informe PYTHON=/caminho/python." >&2
    return 1
  }
  "$1" -c 'import flask, flask_sqlalchemy, gunicorn, prometheus_client' || {
    echo "Dependências da aplicação ausentes. Execute make setup." >&2
    return 1
  }
}

require_cluster() {
  require_command kubectl || return 1
  [[ -s "$LAB_KUBECONFIG" ]] || {
    echo "Kubeconfig isolado ausente: $LAB_KUBECONFIG. Execute make up primeiro." >&2
    return 1
  }
  local context
  context="$(kubectl --kubeconfig "$LAB_KUBECONFIG" config current-context)" || return 1
  [[ "$context" == kind-agent-trap-lab ]] || {
    echo 'Contexto inesperado no kubeconfig isolado; operação recusada.' >&2
    return 1
  }
}

lab_kubectl() {
  kubectl --kubeconfig "$LAB_KUBECONFIG" --request-timeout=10s "$@"
}

require_docker() {
  require_command docker || return 1
  docker info >/dev/null 2>&1 || {
    echo 'Docker indisponível; confira daemon e permissão do socket.' >&2
    return 1
  }
}

# Containerlab needs root. Resolve the binary before sudo, preserving local PATH.
lab_containerlab() {
  local binary
  binary="$(command -v containerlab)" || return 1
  if [[ "$EUID" == 0 ]]; then "$binary" "$@"; else sudo "$binary" "$@"; fi
}

require_containerlab() {
  require_command containerlab || return 1
  if [[ "$EUID" != 0 ]]; then
    require_command sudo || return 1
    sudo -n true 2>/dev/null || {
      echo 'Containerlab exige root: execute sudo -v antes deste comando.' >&2
      return 1
    }
  fi
}
