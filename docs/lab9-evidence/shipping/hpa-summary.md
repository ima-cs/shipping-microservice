# Résultats HPA réellement mesurés



## normal

Débit demandé : 6.0 requêtes/s ; durée réelle de charge : 315.0 s.

Utilisations CPU des trois derniers relevés initiaux : [18.3, 24.4, 24.6] % (request 200m).

Réplicas désirés successifs, toutes phases : 3 → 1.

Premier changement observé après activation HPA : 62.736447 s par rapport au premier relevé de la phase automatique (résolution de mesure, pas temps exact du contrôleur).

HTTP : {'200': 1890} ; total 1890, erreurs 0 (0.00 %), latence moyenne 35.07 ms.

Dernier relevé : 2026-12-30T19:57:12.108502+00:00, 1 désiré(s), 1 prêt(s).



## flash

Débit demandé : 27.0 requêtes/s ; durée réelle de charge : 315.0 s.

Utilisations CPU des trois derniers relevés initiaux : [79.1, 101.9, 93.8] % (request 200m).

Réplicas désirés successifs, toutes phases : 3 → 5 → 4 → 3 → 1.

Premier changement observé après activation HPA : 0.0 s par rapport au premier relevé de la phase automatique (résolution de mesure, pas temps exact du contrôleur).

HTTP : {'200': 7313, 'transport-error': 212, '502': 84} ; total 7609, erreurs 296 (3.89 %), latence moyenne 283.11 ms.

Dernier relevé : 2026-12-30T22:25:33.203637+00:00, 1 désiré(s), 1 prêt(s).



## Interprétation et limites

Normal : CPU initial voisin de 20 %, réduction 3 → 1 conforme au calcul. La fenêtre descendante de 60 s explique le délai ; après redistribution, un Pod absorbe davantage de charge.

Flash : CPU initial proche de 90 % mais mesure HPA au moment de la décision à 100 %, donnant ceil(3 × 100 / 70) = 5, et non 4. Les mesures ultérieures, les démarrages et la redistribution entraînent une descente progressive. Le premier essai a atteint 6 et subi des indisponibilités de métriques ; il est conservé séparément.

La montée en charge n'a pas été sans erreur : timeouts de transport et réponses NGINX 502 sont comptés, donc aucune disponibilité parfaite n'est revendiquée. Le PC mono-nœud partage CPU, mémoire et stockage avec des applications préexistantes ; ces applications n'ont pas été arrêtées. Les limites de capacité et les interruptions de Metrics Server empêchent d'extrapoler une garantie de production.

Un relevé brut ayant cpuMillicores={} signifie métrique absente, jamais CPU nul. Le script initial écrivait 0.0 dans ce cas ; les captures et analyses l'affichent N/A, et le script corrigé utilise null. Les JSON bruts restent conservés sans réécriture.

Le trafic réel est inférieur au débit demandé en saturation : le générateur borne les connexions/tâches et ne crée pas de file d'attente illimitée. Les compteurs enregistrés font foi.
