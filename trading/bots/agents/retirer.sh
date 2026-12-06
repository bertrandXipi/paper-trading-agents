#!/bin/bash
# Retour arrière du bot « agents » : retire UNIQUEMENT le conteneur freqtrade-agents (base, boîte et journaux gardés).
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
docker compose -p trading-agents -f "$ICI/docker-compose.yml" down
if docker ps -a --format '{{.Names}}' | grep -qx freqtrade-agents; then
  echo "Le conteneur existe encore."
  exit 1
fi
echo "freqtrade-agents retiré."
