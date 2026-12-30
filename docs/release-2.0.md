# Validation finale Shipping 2.0 — 30 décembre 2026

Le dépôt individuel `ima-cs/shipping-microservice` intègre par fast-forward le commit LAB 8 `478da58` dans main, sans conflit. Le dépôt collectif n'a pas été modifié.

## Tests exécutés

- Tests unitaires : 11 réussis et 6 sous-tests réussis ; dépendances externes simulées. Un avertissement de dépréciation Starlette/HTTPX.
- Construction Docker Linux amd64 réussie ; dépendances psycopg, Pika et confluent-kafka importables.
- Compose valide ; pile isolée `shipping-final`, distincte de la pile LAB 8 existante : PostgreSQL 16, RabbitMQ et Kafka réels.
- Démarrage du conteneur et vrais appels HTTP GET /health, GET /api/shipments, POST, recherche par commande, répétitions idempotentes et refus de transition invalide : réussis. Orders est un serveur HTTP simulé uniquement pour ces tests.
- Compensation Saga locale envoyée deux fois via le vrai broker RabbitMQ : CANCELLED et une seule entrée inbox PostgreSQL.
- Consommation réelle Kafka : ShipmentCreated, ShipmentCancelled et ShipmentStatusChanged reçus depuis l'outbox transactionnelle.
- Script LAB 8 existant : création concurrente idempotente, compensation, déduplication, rejet de compensation et confirmation Kafka réussis. Orders simulé.
- Migration d'une base SQLite temporaire vers PostgreSQL : premier passage insère, second passage identique n'insère rien ; empreinte de la source inchangée.
- Persistance : après redémarrage du conteneur Shipping, une expédition de test CANCELLED est toujours accessible via HTTP et PostgreSQL.
- Inspection /app : aucun fichier .db, .env, .git, .venv ou readmodel.py dans l'image. Aucun autre microservice métier embarqué ; les bases et brokers restent externes.

La première tentative RabbitMQ a précédé la disponibilité du broker ; la reprise après `rabbitmq-diagnostics ping` a réussi. Les commandes Compose attendent les conteneurs mais les brokers n'ont pas de healthcheck applicatif dans ce prototype.

## Reproduction

Définir POSTGRES_PASSWORD hors Git, puis démarrer :

```bash
docker compose -p shipping-final -f compose.lab8.yaml -f tests/compose.final.yaml config --quiet
docker compose -p shipping-final -f compose.lab8.yaml -f tests/compose.final.yaml up -d --no-build --wait
docker exec shipping-final-rabbitmq-1 rabbitmq-diagnostics -q ping
docker cp tests/final_image_check.py shipping-final-shipping-1:/tmp/final_image_check.py
docker exec -e PYTHONPATH=/app shipping-final-shipping-1 python /tmp/final_image_check.py
```

Le port HTTP de test est 28086. Les scripts de test sont copiés après construction et ne font pas partie de l'image publiée. Les volumes de test sont conservés ; aucun volume existant n'a été supprimé.

## Périmètre et limites

La Saga collective complète, le vrai service Orders et un déploiement Kubernetes/NGINX ne sont pas exécutés ici. Les manifestes sont mis à jour vers 2.0 avec Secret DATABASE_URL et relay séparé ; ils exigent une infrastructure et des secrets externes.
Le Read Model est une application indépendante conservée avec ses preuves, exclue de l'image Shipping, à extraire vers son propre dépôt et sa propre image pour une soumission autonome. Le profil Compose cqrs est facultatif et local.
La publication et le téléchargement du tag 2.0 ainsi que son digest sont vérifiés après création du commit final ; le compte rendu de livraison fournit leurs résultats exacts.
