#!/bin/bash
# Sprint 10 : essai de bout en bout en argent FICTIF sur le vrai bot « agents » (Docker requis).
# débat (moteur factice) → contrôle → appliquer.py → 1 trade dry-run dans la base du bot agents ;
# puis proposition refusée → 0 trade de plus ; puis arrêt posé → 0 trade de plus (arrêt levé à la fin).
# Ne touche ni à freqtrade-fictif ni à CassureRegime (ils ne lisent pas l'état d'arrêt).
set -euo pipefail
RACINE="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$RACINE"
PY=/usr/local/bin/python3
BASE=trading/bots/agents/user_data/tradesv3.dryrun.sqlite
compter() { $PY -I -c "
import sqlite3,sys
try:
    print(sqlite3.connect('file:$BASE?mode=ro', uri=True).execute('select count(*) from trades').fetchone()[0])
except Exception:
    print(0)"; }
attendre_trade() {  # $1 = nombre attendu ; 90 s max
  for _ in $(seq 1 45); do [ "$(compter)" -ge "$1" ] && return 0; sleep 2; done; return 1; }

docker ps --format '{{.Names}}' | grep -qx freqtrade-agents || trading/bots/agents/lancer.sh
$PY -I trading/arret_urgence.py etat >/dev/null || { echo "Arrêt posé avant l'essai : on s'arrête."; exit 1; }

# 0. Rejouable : si un essai précédent a laissé BTC/USDT ouvert, on le ferme par le même canal
#    (proposition « vendre » → contrôle → dépôt), puis on attend que le bot l'ait fermé.
ouvert_btc() { $PY -I -c "
import sqlite3
try:
    c = sqlite3.connect('file:$BASE?mode=ro', uri=True)
    print(c.execute(\"select count(*) from trades where pair='BTC/USDT' and is_open=1\").fetchone()[0])
except Exception:
    print(0)"; }
if [ "$(ouvert_btc)" -gt 0 ]; then
  tmp0=$(mktemp -d)
  $PY -I -c "
import json, datetime
t = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
json.dump({'id': 'essai-fermeture-' + t.strftime('%Y%m%d-%H%M%S'), 'cree_le': t.isoformat(), 'bot': 'agents',
           'action': 'vendre', 'paire': 'BTC/USDT', 'mise_usdt': 0, 'source': 'manuel',
           'justification': 'essai sprint 10 : fermeture de la position laissée par un essai précédent'},
          open('$tmp0/p.json', 'w'))"
  $PY -I trading/controle_propositions.py "$tmp0/p.json"
  $PY -I trading/appliquer.py "$tmp0/p.json"
  for _ in $(seq 1 45); do [ "$(ouvert_btc)" -eq 0 ] && break; sleep 2; done
  [ "$(ouvert_btc)" -eq 0 ] && echo "✓ position BTC de l'essai précédent fermée par le canal" || { echo "✗ position BTC non fermée"; exit 1; }
  rm -rf "$tmp0"
fi
avant=$(compter); echo "trades avant : $avant"

# 1. Débat factice accepté → déposé → 1 trade.
#    freqtrade verrouille une paire jusqu'à la bougie suivante après une sortie (« Auto lock ») : l'essai
#    achète une paire sans position ni sortie récente (SOL, sinon BNB), et ferme sa position à la fin.
avant=$(compter)
paire_essai=""
for jeu in essai_sol essai_bnb; do
  p=$([ "$jeu" = essai_sol ] && echo SOL/USDT || echo BNB/USDT)
  libre=$($PY -I -c "
import sqlite3, datetime
try:
    c = sqlite3.connect('file:$BASE?mode=ro', uri=True)
    n = c.execute(\"select count(*) from trades where pair='$p' and (is_open=1 or close_date > datetime('now','-2 hours'))\").fetchone()[0]
except Exception:
    n = 0
print(1 if n == 0 else 0)")
  [ "$libre" = 1 ] && { paire_essai=$p; jeu_essai=$jeu; break; }
done
[ -n "$paire_essai" ] || { echo "✗ SOL et BNB occupées : relancer l'essai dans 2 h"; exit 1; }
$PY -I trading/agents/debat.py --moteur factice --factice "$RACINE/trading/agents/factice/$jeu_essai"
prop=$(ls -t trading/sortie/agents/debats/*.proposition.json | head -1)
$PY -I trading/appliquer.py "$prop"
attendre_trade $((avant + 1)) && echo "✓ accepté → 1 trade (total $(compter))" || { echo "✗ aucun trade après 90 s"; exit 1; }
apres1=$(compter)

# 2. Proposition refusée (paire hors liste) → appliquer refuse → 0 trade de plus.
tmp=$(mktemp -d)
$PY -I -c "
import json,sys; p=json.load(open('$prop')); p['id']=p['id']+'-refus'; p['paire']='DOGE/USDT'
json.dump(p, open('$tmp/p.json','w'))"
$PY -I trading/controle_propositions.py "$tmp/p.json" || true
if $PY -I trading/appliquer.py "$tmp/p.json"; then echo "✗ une proposition refusée a été déposée"; exit 1; fi
sleep 20; [ "$(compter)" -eq "$apres1" ] && echo "✓ refusé → 0 trade" || { echo "✗ trade après refus"; exit 1; }

# 3. Arrêt posé → le débat ne démarre pas, rien n'est déposé, 0 trade de plus.
$PY -I trading/arret_urgence.py poser "essai sprint 10"
trap '$PY -I trading/arret_urgence.py lever >/dev/null' EXIT
code=0; $PY -I trading/agents/debat.py --moteur factice || code=$?
[ "$code" -eq 5 ] && echo "✓ arrêt posé → débat refusé (exit 5)" || { echo "✗ débat lancé malgré l'arrêt"; exit 1; }
sleep 20; [ "$(compter)" -eq "$apres1" ] && echo "✓ arrêt posé → 0 trade" || { echo "✗ trade malgré l'arrêt"; exit 1; }
rm -rf "$tmp"
# 4. Remise en état : arrêt levé, puis la position de l'essai est fermée par le même canal.
$PY -I trading/arret_urgence.py lever >/dev/null
trap - EXIT
tmp4=$(mktemp -d)
$PY -I -c "
import json, datetime
t = datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0)
json.dump({'id': 'essai-fin-' + t.strftime('%Y%m%d-%H%M%S'), 'cree_le': t.isoformat(), 'bot': 'agents',
           'action': 'vendre', 'paire': '$paire_essai', 'mise_usdt': 0, 'source': 'manuel',
           'justification': 'essai sprint 10 : fermeture de la position de l essai'}, open('$tmp4/p.json', 'w'))"
$PY -I trading/controle_propositions.py "$tmp4/p.json" >/dev/null
$PY -I trading/appliquer.py "$tmp4/p.json"
rm -rf "$tmp4"
$PY -I trading/invariants.py --tous-actifs | tail -1
echo "Essai terminé : arrêt levé."
