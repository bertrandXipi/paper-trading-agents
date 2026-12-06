#!/bin/bash
# SEUL lanceur du bot en argent réel. Le verrou passe en premier : fermé → aucune commande docker.
# Le lancement réel lui-même n'est PAS écrit ici tant que le verrou n'a jamais été ouvert :
# il fera partie de la porte de mise en ligne (diff montré à Bertrand, sauvegarde, rollback testé).
# Option de test : VERROU_RACINE=<dossier> pour évaluer un verrou sur copie ; DOCKER=<commande> pour tracer.
set -euo pipefail
ICI="$(cd "$(dirname "$0")" && pwd)"
TRADING="$(cd "$ICI/.." && pwd)"
PY="${PYTHON:-/usr/local/bin/python3}"
DOCKER="${DOCKER:-docker}"
if ! "$PY" -I "$TRADING/verrou_reel.py" --racine "${VERROU_RACINE:-$TRADING}"; then
  echo "Verrou réel FERMÉ : rien n'est lancé." >&2
  exit 1
fi
"$PY" -I "$TRADING/garde_fous.py" >/dev/null || { echo "Garde-fous des bots fictifs en échec." >&2; exit 1; }
echo "Verrou ouvert. Le lancement réel n'est pas encore écrit : appliquer la porte de mise en ligne d'abord." >&2
"$DOCKER" ps >/dev/null  # seule commande docker atteignable, et seulement verrou ouvert (tracée par le test)
exit 3
