# Shipping microservice

Microservice de gestion des expéditions du projet collectif [MSOA E-commerce](https://github.com/DOUAEM449/MSOA-E-com-Microservices), responsable : Imane Ibnchakroune. Il crée les expéditions associées aux commandes payées, expose leur suivi et applique les transitions de statut. Une demande peut arriver par REST ou par RabbitMQ. Le code comprend les contributions Shipping des LAB 4 à 7, extraites du dépôt collectif.

## Archive historique LAB 8 — 2.0

Dépôt individuel : https://github.com/ima-cs/shipping-microservice.
Image finale : [imaneibnchakroune9/shipping-service:2.0](https://hub.docker.com/r/imaneibnchakroune9/shipping-service/tags?name=2.0). Le tag historique 1.0 est conservé ; les références 1.0 ci-dessous décrivent le LAB 7.
Python/FastAPI utilise PostgreSQL 16 via psycopg lorsque `DATABASE_URL=postgresql://USER:PASSWORD@postgres:5432/shipping` est définie. Sans cette variable, SQLite reste disponible.

Depuis la racine du dépôt individuel :

```powershell
Copy-Item .env.example .env
# Choisir POSTGRES_PASSWORD (URL-safe) et adapter ORDERS_URL dans .env, jamais dans Git.
docker compose -f compose.lab8.yaml config --quiet
docker build --platform linux/amd64 -t imaneibnchakroune9/shipping-service:2.0 .
docker compose -f compose.lab8.yaml up -d --no-build
Invoke-RestMethod http://127.0.0.1:18086/health
Invoke-RestMethod http://127.0.0.1:18086/api/shipments
docker pull imaneibnchakroune9/shipping-service:2.0
```

Shipping écoute toujours sur 8086 ; Compose expose 18086. PostgreSQL, RabbitMQ et Kafka restent des conteneurs externes. Orders reste externe et doit confirmer les commandes PAID. Le volume `shipping-pg` conserve les données ; éviter `down -v` pour les préserver.
La migration `python migrate_sqlite.py chemin/vers/copie.db` exige DATABASE_URL et les dépendances installées : source en lecture seule, copie transactionnelle, reprise idempotente des lignes identiques, rejet des conflits. Ne pas copier la base locale dans l'image.

La Saga locale consomme `ShipmentCancelRequested` via RabbitMQ et compense PREPARING vers CANCELLED. L'inbox déduplique messageId ; l'outbox transactionnelle est publiée par `relay` vers Kafka au moins une fois. Les consommateurs doivent dédupliquer eventId. Les snapshots séquencés alimentent CQRS. La Saga collective reste à intégrer et n'est pas validée par les seuls tests locaux.

Le prototype `readmodel.py` est une application indépendante (API sur 8091, consommateur Kafka et stockage propres). Son code, ses tests, le rapport PDF et ses preuves restent conservés pour traçabilité. Il est exclu de l'image Shipping par COPY explicites. Il doit être extrait vers un dépôt et une image publiés distincts pour respecter les consignes du professeur. `Dockerfile.readmodel` et le profil Compose `--profile cqrs` servent uniquement à reproduire le LAB 8 localement ; aucune image Read Model n'est publiée ici.

Les fichiers personnels, secrets, bases locales et caches sont exclus de l'image. Les résultats réels et les limites figurent dans [docs/release-2.0.md](docs/release-2.0.md).

## Technologies

Python 3.12, FastAPI, Uvicorn, SQLite, HTTPX, RabbitMQ (Pika), Kafka (confluent-kafka), Docker, Kubernetes et NGINX. Image publiée : [imaneibnchakroune9/shipping-service:1.0](https://hub.docker.com/r/imaneibnchakroune9/shipping-service).

## API REST

| Méthode | Chemin | Rôle |
| --- | --- | --- |
| GET | `/health` | État du processus HTTP |
| GET | `/api/shipments` | Liste des expéditions |
| GET | `/api/shipments/order/{orderId}` | Expédition d'une commande |
| POST | `/api/shipments` | Création idempotente : `{"orderId":"...","address":{"name":"...","address":"...","city":"..."}}` |
| PATCH | `/api/shipments/{id}/status` | Progression : `{"status":"SHIPPED"}` |

Documentation interactive : http://localhost:8086/docs ; contrat détaillé : [API_CONTRACT.md](API_CONTRACT.md). Les transitions sont `PREPARING → SHIPPED → IN_TRANSIT → DELIVERED`. Une commande doit être payée pour créer une expédition.

## Dépendances et configuration

| Variable | Valeur locale par défaut | Utilisation |
| --- | --- | --- |
| `ORDERS_URL` | `http://localhost:8084` | Vérification des commandes et synchronisation des statuts. Orders doit être accessible pour créer une nouvelle expédition. |
| `RABBITMQ_URL` | `amqp://guest:guest@localhost:5672/%2F` | Consommation de `ShipmentRequested` depuis `shipping_requests`. |
| `KAFKA_BOOTSTRAP_SERVERS` | `localhost:9092` | Publication des événements Shipping. |
| `KAFKA_TOPIC` | `ecommerce-events` | Topic des événements `ShipmentCreated` et `ShipmentStatusChanged`. |

Avec DATABASE_URL, PostgreSQL doit être disponible au démarrage. Le consommateur RabbitMQ retente la connexion. PostgreSQL enregistre les événements dans une outbox transactionnelle ; le processus externe `outbox_worker.py` de la même image retente la livraison Kafka. En mode historique SQLite seulement, Kafka reste au mieux. `/health` ne vérifie pas les dépendances. Fournir PostgreSQL, Orders, RabbitMQ et Kafka séparément.

## Installation et exécution locale

Depuis la racine, avec Python 3.12 (PowerShell) :

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8086
```

Sous Linux/macOS : `python3.12 -m venv .venv`, puis `.venv/bin/pip install -r requirements.txt` et `.venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8086`. La base `db/shipping.db` est créée et initialisée au premier démarrage à partir des scripts SQL ; elle contient des données de démonstration.

Tests unitaires (les dépendances externes sont simulées) :

```powershell
.\.venv\Scripts\python.exe -m pip install pytest
.\.venv\Scripts\python.exe -m pytest -q tests
```

Pour les tests RabbitMQ réels sur un broker dédié, voir [H3.md](H3.md).

## Docker

```bash
docker build -t shipping-service:local .
docker run --rm -p 8086:8086 --name shipping shipping-service:local
docker pull imaneibnchakroune9/shipping-service:1.0
```

`localhost` dans le conteneur désigne le conteneur lui-même : fournir `-e ORDERS_URL=...`, `-e RABBITMQ_URL=...` et `-e KAFKA_BOOTSTRAP_SERVERS=...` avec des adresses accessibles depuis le réseau Docker. La base du conteneur est éphémère sans volume ; pour la conserver, monter un volume nommé sur `/app/db` lors du premier lancement (`-v shipping-data:/app/db`), en préservant les scripts SQL présents dans l'image.

## Kubernetes et NGINX

Prérequis : cluster et `kubectl` configurés, image accessible, services Orders, RabbitMQ et Kafka déployés ou variables de `k8s/deployment.yaml` adaptées. Le manifeste utilise leurs noms DNS `orders`, `rabbitmq` et `kafka` dans le namespace courant ; fournir les identifiants nécessaires via un Secret si besoin.

```bash
kubectl apply -f k8s/deployment.yaml -f k8s/service.yaml
kubectl rollout status deployment/shipping-service --timeout=120s
python k8s/configure_nginx.py
kubectl exec deployment/shipping-nginx -- nginx -t
kubectl port-forward svc/shipping-nginx 18080:80
```

Le script attend exactement trois Pods Shipping prêts, attribue les poids NGINX 6:4:3, crée la ConfigMap et déploie NGINX. Il faut le relancer après un remplacement de Pod pour actualiser ses adresses. Le NodePort est 30086 ; le port-forward expose `/health` sur http://localhost:18080/health.

Les manifestes finaux utilisent l'image 2.0 et le Secret `shipping-database`, clé `database-url`, pour partager PostgreSQL entre les trois réplicas. Déployer PostgreSQL avec stockage persistant et créer ce Secret hors Git. Appliquer aussi `kubectl apply -f k8s/relay.yaml` pour publier l'outbox Kafka. Adapter RabbitMQ avec des identifiants fournis par Secret. Le mode SQLite historique ne convient pas aux réplicas partagés.

Les documents [LAB 6](docs/lab6-shipping-answers.md) et [LAB 7](docs/lab7-shipping-answers.md) conservent le contexte historique du monorepo ; leurs anciennes commandes doivent être remplacées par celles de ce README.
