#!/bin/bash
# Lancement hebdo (launchd) : relève les dépôts puis commite la fiche en local sur `travail`.
# Jamais de push. Journal : logs/hebdo.log.
set -euo pipefail
PROJET="$(cd "$(dirname "$0")/.." && pwd)"
cd "$PROJET"
mkdir -p logs
exec >>logs/hebdo.log 2>&1
echo "=== $(date '+%Y-%m-%d %H:%M:%S')"

branche="$(/usr/bin/git branch --show-current)"
if [ "$branche" != "travail" ]; then
  echo "Branche $branche ≠ travail : rien n'est lancé."
  exit 1
fi

/usr/local/bin/python3 -I veille.py
# Bilan des bots fictifs (un section par bot du registre trading/bots.py) :
# un échec ne doit pas empêcher le commit de la veille.
/usr/local/bin/python3 -I trading/bilan.py || echo "Bilan trading en échec (bot arrêté ? réseau ?)"

/usr/bin/git add sortie/fiche.md data/historique.json
[ -f trading/sortie/bilan.md ] && /usr/bin/git add trading/sortie/bilan.md
for ref in trading/sortie/reference*.json; do [ -f "$ref" ] && /usr/bin/git add "$ref"; done
if /usr/bin/git diff --cached --quiet; then
  echo "Aucun changement à commiter."
else
  /usr/bin/git commit -q -m "veille: relevé hebdo du $(date +%Y-%m-%d)" && echo "Commit local fait."
fi
