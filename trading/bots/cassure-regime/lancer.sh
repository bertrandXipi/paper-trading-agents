#!/bin/bash
# Lance (ou relance) le bot fictif CassureRegime. Ne touche jamais au projet compose « trading ».
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
TRADING="$(cd "$ICI/../.." && pwd)"
/usr/local/bin/python3 -I "$TRADING/garde_fous.py" >/dev/null || { echo "Garde-fous en échec : rien n'est lancé."; exit 1; }
/usr/local/bin/python3 -I "$TRADING/minimums_ordre.py" cassure-regime >/dev/null || { echo "Minimums d'ordre non respectés : rien n'est lancé."; exit 1; }
mkdir -p "$ICI/user_data/logs"
docker compose -p trading-cassure-regime -f "$ICI/docker-compose.yml" up -d
