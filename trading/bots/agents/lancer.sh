#!/bin/bash
# Lance (ou relance) le bot fictif « agents ». Ne touche à aucun autre projet compose.
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
TRADING="$(cd "$ICI/../.." && pwd)"
/usr/local/bin/python3 -I "$TRADING/garde_fous.py" >/dev/null || { echo "Garde-fous en échec : rien n'est lancé."; exit 1; }
/usr/local/bin/python3 -I "$TRADING/minimums_ordre.py" agents >/dev/null || { echo "Minimums d'ordre non respectés : rien n'est lancé."; exit 1; }
mkdir -p "$ICI/user_data/logs" "$ICI/user_data/boite" "$TRADING/sortie/agents" "$TRADING/etat"
docker compose -p trading-agents -f "$ICI/docker-compose.yml" up -d
