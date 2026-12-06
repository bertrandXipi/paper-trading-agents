# Comparatif des stratégies

Généré le 25/10/2026 11:21 (paramètres figés, sans nouveau réglage).

- Période de réglage : 2024-10-25 → 2026-04-25 (paramètres cherchés ici).
- Période de test : 2026-04-25 → 2026-10-25 (jamais vue au réglage, seule à juger).
- Capital fictif 1000 USDT, jusqu'à 8 positions de 1/8, frais Binance inclus.
- Retenue si, en test : résultat > 0, > détention du panier, et ≥ 30 trades.

## Période de test (celle qui juge)

| stratégie | résultat | détention | perte max | trades | gagnants | verdict |
|---|---|---|---|---|---|---|
| CassureDonchian | +14.95 % | +4.51 % | 4.9 % | 106 | 40 | retenue |
| CroisementEma | +7.30 % | +4.51 % | 12.4 % | 171 | 38 | retenue |
| FiltreTendance | +5.01 % | +4.51 % | 17.0 % | 250 | 36 | retenue |
| RetourBollinger | +3.44 % | +4.51 % | 0.2 % | 15 | 14 | écartée (pas mieux que la détention, moins de 30 trades) |
| TendanceRsi | +2.31 % | +4.51 % | 7.1 % | 187 | 142 | écartée (pas mieux que la détention) |

## Période de réglage (pour mémoire : flatteuse par construction)

| stratégie | résultat | détention | perte max | trades | paramètres |
|---|---|---|---|---|---|
| TendanceRsi | -36.71 % | +2.47 % | 45.5 % | 549 | défaut du code |
| CroisementEma | -1.23 % | +2.47 % | 48.4 % | 515 | ema_lente=200, ema_rapide=20 |
| CassureDonchian | +33.68 % | +2.47 % | 20.7 % | 311 | entree=168, sortie=24 |
| RetourBollinger | -8.99 % | +2.47 % | 12.3 % | 70 | ecart=3.0, rsi_achat=20 |
| FiltreTendance | +42.80 % | +2.47 % | 23.0 % | 484 | moyenne=720, marge=0.0 |

## Conclusion

Retenue(s) : CroisementEma, CassureDonchian, FiltreTendance. À confirmer en argent fictif avant toute autre étape.
