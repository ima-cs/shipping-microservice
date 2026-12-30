# Preuves LAB 9 — Shipping — Imane Ibnchakroune

Les transcriptions proviennent des tests réellement exécutés le 30 décembre 2026, sans token, mot de passe ni clé privée.

| Question | Réponse / code | Preuve |
|---|---|---|
| Q1 | docs/lab9-shipping-answers.md, calculs 20/90 %, 1/4 | Calculs théoriques explicités |
| Q2 | k8s/hpa.yaml, deployment.yaml, nginx-hpa.yaml ; scripts/hpa_load.py | YAML et ressources validés sur kind |
| Q3 | scripts/run_hpa_experiment.py | hpa-normal.json, hpa-flash.json ; *-load.txt et *-events.txt |
| Q4 | security.py et routes.py | Matrice des droits, tests/test_security.py |
| Q5 | Auth collectif figé à 73a76dc (aucune modification) | jwt-mtls-http.txt : vraie inscription/authentification RS256 |
| Q6 | Validation Shipping locale ; frontend/Gateway collectifs existants | Même transcription, accès direct et via Gateway |
| Q7 | tests/test_security.py ; scripts/run_lab9_checks.py | jwt-mtls-http.txt, unit-tests.txt, jwt.png |
| Q8 | Analyse des communications et PKI dans les réponses | Certificats de test générés hors Git |
| Q9 | orders_client.py, scripts/dev_certs.py, compose.lab9.yaml | Vrai Shipping → vrai Orders en mTLS |
| Q10 | tests/lab9_mtls_check.py | jwt-mtls-http.txt, mtls.png : approuvé/absent/autre CA/mauvais SAN/service interdit |
| Q11 | Réponses théoriques pour comptable/stock/fournisseurs | docs/lab9-shipping-answers.md |
| Q12 | Aucun scénario Shipping dans le sujet | Non applicable, implémentation à Payments/Inventory/Catalog |

## Expériences et traçabilité

Les fichiers JSON HPA contiennent les vrais horodatages UTC, le nombre désiré/prêt, les valeurs CPU de Metrics Server et les statuts HPA. La calibration est distinguée des scénarios de validation. Les fichiers *-events.txt contiennent les décisions du contrôleur, les *-load.txt les compteurs HTTP du générateur borné.
La charge est composée uniquement de lectures de données de test. Chaque expérience réinitialise trois réplicas avant d'activer le HPA ; il n'y a pas de scaling manuel pendant la phase automatique.
Les éventuelles erreurs de calibration et retards de l'API Kubernetes sont conservés et expliqués ; ils ne sont pas présentés comme des validations réussies.

Les PNG sont de vraies captures Chromium/Playwright d'un visualiseur HTML des transcriptions enregistrées. Ils sont légendés comme tels et ne prétendent pas être des captures de terminal. Les HTML, textes et JSON sources sont fournis pour vérifier chaque résultat. Le lancement Edge ayant dépassé son délai, un Chromium correspondant à Playwright a été installé ; aucune capture n'a été inventée.

## Réel, simulé, restant

- Réels : FastAPI, PostgreSQL, Auth, Orders, Gateway, mTLS, RabbitMQ, Kafka, kind, Metrics Server, NGINX et décisions HPA.
- Préparation de données : comptes de test et commandes PAID dans PostgreSQL Orders isolé ; aucun paiement ni checkout collectif exécuté.
- Unitaires : mocks de dépendances historiques et identité ADMIN injectée uniquement dans les anciens tests métier ; nouveaux tests de sécurité avec JWT signés.
- Non validés : Saga collective complète, TLS/ACL de production pour tous les brokers et SQL, déploiement multi-nœuds hautement disponible.

Les clés et certificats de développement sont exclus des livrables ; scripts/dev_certs.py permet de les recréer. Le rapport et l'archive finaux contiennent le commit main, la PR et le digest Docker dans release-lab9.json, fournis après publication.
