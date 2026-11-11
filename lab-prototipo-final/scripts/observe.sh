#!/usr/bin/env bash
set -Eeuo pipefail
source "$(dirname -- "${BASH_SOURCE[0]}")/common.sh"
require_cluster
require_command hubble
"$ROOT/scripts/access.sh" up
capture="$STATE/hubble.jsonl"
echo "Capturando Hubble L7 em $capture (Ctrl-C encerra); falhas do CLI aparecem no terminal."
hubble observe --server localhost:4245 --follow --namespace agent-trap-lab --type l7 --output jsonpb |
  tee -a "$capture"
