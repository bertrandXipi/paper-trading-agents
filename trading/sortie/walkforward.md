# Validation en marche avant (walk-forward)

Généré le 2026-10-25 11:54 UTC. Réglage sur les 12 mois précédant chaque fenêtre, test sur 6 mois jamais vus, fenêtres mises bout à bout de 2022-01 à 2026-10.
Capital fictif 1000 USDT, 8 positions de 1/8 réinvesties, frais Binance 0,1 % par ordre. Détention : panier des 8 paires à parts égales, sans frais.

## Courbe hors échantillon, fenêtres mises bout à bout

| | résultat | rendement/an | perte max | Calmar | trades | fenêtres > 0 | sans 3 meilleurs | bootstrap P(gain>0) | verdict |
|---|---|---|---|---|---|---|---|---|---|
| **Détention** | -4.6 % | -1.0 % | 76.1 % | -0.01 | — | 5/10 | — | — | référence |
| CassureRegime | +98.4 % | +15.3 % | 32.0 % | 0.48 | 860 | 4/10 | +25.3 % | 99 % | non |
| FiltreTendance | +101.9 % | +15.7 % | 52.7 % | 0.30 | 2359 | 5/10 | +19.9 % | 99 % | non |
| CroisementEma | +26.6 % | +5.0 % | 57.1 % | 0.09 | 2773 | 4/10 | -9.6 % | 90 % | non |
| CassureDonchian | +7.4 % | +1.5 % | 48.2 % | 0.03 | 1634 | 5/10 | -31.9 % | 85 % | non |

## Les 5 critères (fixés avant les résultats)

| stratégie | 1 résultat > 0 | 2 Calmar > détention | 3 ≥ 6 fenêtres > 0 | 4 bootstrap ≥ 90 % | 5 > 0 sans 3 meilleurs |
|---|---|---|---|---|---|
| CassureDonchian | ✓ | ✓ | ✗ | ✗ | ✗ |
| CassureRegime | ✓ | ✓ | ✗ | ✓ | ✓ |
| CroisementEma | ✓ | ✓ | ✗ | ✓ | ✗ |
| FiltreTendance | ✓ | ✓ | ✗ | ✓ | ✓ |

## Fenêtre par fenêtre (résultat de la fenêtre de test)

| fenêtre | détention | CassureDonchian | CassureRegime | CroisementEma | FiltreTendance |
|---|---|---|---|---|---|
| 2022-01 | -68.2 % | -31.8 % (394) | -3.9 % (42) | -35.0 % (494) | -3.4 % (230) |
| 2022-07 | -20.5 % | -21.4 % (95) | -18.9 % (72) | -10.0 % (179) | -17.3 % (355) |
| 2023-01 | +40.5 % | +10.4 % (60) | -1.6 % (57) | +24.9 % (147) | +21.0 % (77) |
| 2023-07 | +125.1 % | +94.4 % (71) | +102.0 % (49) | +56.5 % (336) | +79.5 % (264) |
| 2024-01 | +17.4 % | -22.0 % (257) | -1.2 % (165) | -0.4 % (420) | +2.6 % (279) |
| 2024-07 | +75.9 % | +41.8 % (171) | +25.6 % (136) | +74.5 % (369) | +61.3 % (263) |
| 2025-01 | -18.9 % | -20.5 % (192) | -18.6 % (137) | -19.2 % (349) | -23.7 % (389) |
| 2025-07 | -10.8 % | +4.5 % (222) | +13.1 % (127) | -16.1 % (352) | -6.7 % (399) |
| 2026-01 | -43.4 % | -12.8 % (112) | -3.1 % (32) | -19.7 % (74) | -19.8 % (50) |
| 2026-07 | +41.3 % | +15.6 % (60) | +15.4 % (43) | +16.3 % (53) | +22.5 % (53) |

Entre parenthèses : nombre de trades.

## Conclusion

**Aucune stratégie ne remplit les 5 critères.** On ne les retouche pas pour les faire passer : il faut une autre idée, testée avec la même méthode.
