# LAB 8 — Shipping : exécution

Dans ce dépôt individuel, le code et le rapport PDF sont à la racine. Python 3.12, Docker et Docker Compose sont requis. Le projet conserve les fonctionnalités LAB 4–7 ; PostgreSQL est activé par `DATABASE_URL`, sinon Shipping utilise SQLite. Voir README.md pour la version finale 2.0 et la séparation du prototype CQRS.

Dans PowerShell, depuis la racine du dépôt individuel :

```powershell
Copy-Item .env.example .env
# Modifier POSTGRES_PASSWORD dans .env : valeur locale URL-safe, sans caractères spéciaux.
docker compose -f compose.lab8.yaml config --quiet
docker compose -f compose.lab8.yaml --profile cqrs up -d --build
Invoke-RestMethod http://127.0.0.1:18086/health
Invoke-RestMethod http://127.0.0.1:18091/api/dashboard/shipping
```

Orders reste externe et doit être configuré avec `ORDERS_URL`. La création réelle d'une expédition exige une commande PAID. Les autres services ne sont pas inclus. Ne pas utiliser les valeurs locales en production. Les volumes persistent après `docker compose down` ; `down -v` efface les données et ne doit être utilisé que si souhaité.

Tests unitaires avec Python 3.12 :

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt pytest
.\.venv\Scripts\python -m pytest -q tests
```

Migration depuis une copie lisible de SQLite : fournir `DATABASE_URL` pointant vers une base PostgreSQL accessible depuis le système hôte, puis `python migrate_sqlite.py chemin/vers/shipping.db`. Le script ne modifie pas la source. Une migration doit être préparée sur une base vide ou identique ; les conflits de données arrêtent la transaction.

Pour le test d'intégration de démonstration, dans un environnement Compose démarré, copier le fichier dans le conteneur (`docker cp tests/lab8_integration.py NOM_CONTENEUR_SHIPPING:/app/lab8_integration.py`) puis exécuter `docker exec NOM_CONTENEUR_SHIPPING python /app/lab8_integration.py`. Orders est simulé et PostgreSQL/Kafka sont réels. `docker compose ps` fournit le nom du conteneur.

L'outbox est relayée par le service `relay`. Le dashboard est une projection Shipping seule, pas le tableau collectif. L'inbox Saga et la compensation PREPARING sont des adaptations locales ; l'orchestrateur et les autres compensations sont à intégrer collectivement. Kafka et PostgreSQL uniques ne sont pas hautement disponibles. Les manifestes LAB 7 ne déploient pas automatiquement cette version : voir `k8s/lab8-patch.yaml`.

Le détail des résultats, de Q1 à Q14 et des limites figure dans le rapport. Les fichiers `evidence/` sont des sorties réelles ; les intégrations non exécutées y sont signalées dans le rapport.
