#!/bin/bash
# Retour arrière du sprint 6 : retire UNIQUEMENT le conteneur freqtrade-cassure-regime.
# Garde sa base et ses journaux (user_data). freqtrade-fictif n'est pas concerné (autre projet compose).
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
docker compose -p trading-cassure-regime -f "$ICI/docker-compose.yml" down
if docker ps -a --format '{{.Names}}' | grep -qx freqtrade-cassure-regime; then
  echo "Le conteneur existe encore."
  exit 1
fi
echo "freqtrade-cassure-regime retiré."
