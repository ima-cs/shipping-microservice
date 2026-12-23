# Shipping microservice

Microservice de gestion des expéditions du projet collectif [MSOA E-commerce](https://github.com/DOUAEM449/MSOA-E-com-Microservices), responsable : Imane Ibnchakroune. Il crée les expéditions associées aux commandes payées, expose leur suivi et applique les transitions de statut. Une demande peut arriver par REST ou par RabbitMQ. Le code comprend les contributions Shipping des LAB 4 à 7, extraites du dépôt collectif.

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

Le service démarre sans les autres composants, mais leurs fonctionnalités respectives exigent qu'ils soient disponibles. Le consommateur RabbitMQ retente la connexion ; la publication Kafka est au mieux et sa livraison n'est pas garantie. `/health` ne vérifie pas les dépendances. Aucun code des autres microservices n'est inclus. Fournir Orders, RabbitMQ et Kafka séparément ; adapter les variables à leurs adresses réelles. Les identifiants RabbitMQ indiqués sont ceux d'un broker de développement local.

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

**Limite majeure :** les trois réplicas ont chacun une base SQLite locale et éphémère. Les lectures, l'unicité des commandes et les messages ne sont pas cohérents entre réplicas ; les données disparaissent lors du remplacement d'un conteneur. Cette configuration illustre le LAB 7 et ne convient pas à un usage nécessitant un stockage fiable partagé. Une base transactionnelle réseau et une stratégie de livraison des événements sont nécessaires.

Les documents [LAB 6](docs/lab6-shipping-answers.md) et [LAB 7](docs/lab7-shipping-answers.md) conservent le contexte historique du monorepo ; leurs anciennes commandes doivent être remplacées par celles de ce README.
