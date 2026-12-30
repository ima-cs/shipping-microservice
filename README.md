# Shipping — LAB 9 : Résilience et sécurité

**Imane Ibnchakroune** — Projet universitaire MSOA e-commerce, LAB 4 à 9.

- Dépôt individuel : https://github.com/ima-cs/shipping-microservice
- Image finale : **imaneibnchakroune9/shipping-service:3.0**, Linux amd64
- Docker Hub : https://hub.docker.com/r/imaneibnchakroune9/shipping-service/tags?name=3.0
- [Réponses Q1–Q12](docs/lab9-shipping-answers.md) · [Checklist](docs/lab9-checklist.md) · [Preuves](docs/lab9-evidence/shipping/README.md)

## Architecture

Python 3.12, FastAPI sur **8086**, PostgreSQL (psycopg), RabbitMQ (Pika), Kafka (confluent-kafka), Docker, Kubernetes HPA et NGINX.
Auth émet un JWT RS256 ; Gateway le transmet ; Shipping valide localement puis autorise selon rôle et propriété vérifiée auprès d'Orders en mTLS.
PostgreSQL conserve expéditions, inbox Saga et outbox ; un conteneur relay de la même image publie les événements Kafka.
Tous les réplicas partagent la base et la queue RabbitMQ, avec idempotence et ACK manuel après persistance.

L'image n'embarque que Shipping. Auth, Orders, Gateway, PostgreSQL, RabbitMQ et Kafka sont externes. Le prototype CQRS autonome `readmodel.py`, son rapport et ses preuves restent conservés dans le dépôt mais sont exclus de l'image ; un dépôt et une image distincts restent requis pour sa soumission autonome.
Les tags historiques 1.0 et 2.0 restent conservés ; [documentation LAB 8 archivée](docs/README-LAB8.md), [LAB 8](LAB8_README.md), [LAB 6](docs/lab6-shipping-answers.md), [LAB 7](docs/lab7-shipping-answers.md).

## API et autorisation

| Méthode et chemin | Autorisation |
|---|---|
| GET /health | Public, processus actif |
| GET /ready | Public, connexion SQL disponible sans détail sensible |
| GET /docs, /redoc, /openapi.json | Public, schémas uniquement |
| GET /api/shipments | ADMIN |
| GET /api/shipments/order/{orderId} | CUSTOMER propriétaire ou ADMIN |
| POST /api/shipments | CUSTOMER propriétaire ou ADMIN ; nouvelle commande PAID |
| PATCH /api/shipments/{id}/status | ADMIN |

POST : `{"orderId":"...","address":{"name":"...","address":"...","city":"..."}}`.
PATCH : `{"status":"SHIPPED"}`. Progression PREPARING → SHIPPED → IN_TRANSIT → DELIVERED.
Une création répétée renvoie le même identifiant (201 puis 200). La propriété est contrôlée même lors d'une répétition.
Les demandes RabbitMQ et la compensation locale PREPARING → CANCELLED restent sur la queue durable `shipping_requests` ; aucune route HTTP Saga anonyme n'est ajoutée.
`401` : identité absente/invalide ; `403` : rôle ou propriété insuffisants, y compris si Orders ne peut pas prouver la propriété.

## Variables et secrets

| Variable | Configuration |
|---|---|
| DATABASE_URL | `postgresql://USER:PASSWORD@postgres:5432/shipping` ; nécessaire pour LAB 8/9 partagé |
| JWT_PUBLIC_KEY_FILE | Chemin obligatoire de la clé RSA publique Auth, montée en lecture seule |
| ORDERS_URL | `https://orders:8444` ; le SAN serveur doit contenir orders |
| ORDERS_TLS_DIR | Dossier contenant ca.crt, tls.crt et tls.key de Shipping |
| RABBITMQ_URL | URL AMQP avec identifiants, queue shipping_requests |
| KAFKA_BOOTSTRAP_SERVERS | Adresse des brokers ; `kafka:19092` en Compose |
| KAFKA_TOPIC | `ecommerce-events` par défaut |
| POSTGRES_PASSWORD | Compose uniquement, valeur URL-safe locale hors Git |

Contrat JWT collectif : RS256 fixé, iss=auth-service, aud=msoa-api, sub/iat/exp requis, role CUSTOMER ou ADMIN ; nbf vérifié si présent, tolérance d'horloge 10 s. Validité Auth utilisateur 30 min, partenaires 15 min. Les scopes de partenaires n'accordent pas de droit Shipping.
Shipping refuse de démarrer sans clé publique. Il ne contacte pas Auth pour vérifier chaque requête et ne fait pas confiance aux headers X-Role/X-User.
Le mTLS vérifie CA, nom serveur et certificat client, avec TLS 1.2 minimum ; aucune désactivation TLS. Le sidecar collectif HTTP est supporté uniquement sur loopback (défaut 127.0.0.1:9084), à condition qu'il authentifie ensuite Orders par mTLS.

Les fichiers `secrets/`, `.env`, clés privées, bases locales et caches sont ignorés. La CA privée et la clé privée JWT ne sont jamais montées dans Shipping. Les certificats de développement ne doivent pas être utilisés en production.

## Lancement local isolé et tests réels

Prérequis : Python 3.12, Git, Docker Desktop Linux, Docker Compose récent (support !override/!reset), accès réseau pour récupérer les fixtures collectives et dépendances. Le code collectif est figé au commit 73a76dc et ne fait jamais partie de l'image Shipping.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m playwright install chromium
.\scripts\prepare_collective.ps1
.\.venv\Scripts\python scripts/dev_certs.py secrets/lab9
.\.venv\Scripts\python scripts/dev_certs.py secrets/rogue
$env:POSTGRES_PASSWORD = [guid]::NewGuid().ToString('N')
Set-Content secrets/runtime.env ('POSTGRES_PASSWORD=' + $env:POSTGRES_PASSWORD)
docker compose --env-file secrets/runtime.env -p shipping-lab9 -f compose.lab8.yaml -f compose.lab9.yaml config --quiet
docker compose --env-file secrets/runtime.env -p shipping-lab9 -f compose.lab8.yaml -f compose.lab9.yaml up -d --build --wait
docker exec shipping-lab9-rabbitmq-1 rabbitmq-diagnostics -q ping
.\.venv\Scripts\python scripts/run_lab9_checks.py
```

Le générateur refuse d'écraser un dossier de clés non vide. Conserver le même runtime.env pour redémarrer les volumes PostgreSQL existants ; ne pas régénérer le mot de passe sans mettre à jour les bases.
Ports locaux : Shipping 38086, Auth 38081, Gateway 38080. Le script enregistre Shipping dans le registre Gateway avec authentification, crée des comptes de test et prépare uniquement des commandes PAID dans la base Orders isolée.
Auth, Orders, Gateway, TLS, PostgreSQL, RabbitMQ et Kafka sont réels ; aucun paiement ni checkout collectif complet n'est prétendu validé.
Les tokens de suivi restent dans secrets/test-session.json ignoré. `docker compose down` préserve les volumes ; ne pas utiliser down -v pour les conserver.

## Tests unitaires et migration

```powershell
.\.venv\Scripts\python -m pytest -q tests
```

Les anciens tests HTTP métier injectent explicitement une identité ADMIN uniquement via pytest, tandis que les nouveaux tests de sécurité utilisent de vrais JWT signés. Les mocks des dépendances dans les anciens tests sont maintenus et identifiés.
Migration SQLite historique : fournir DATABASE_URL puis `python migrate_sqlite.py chemin/vers/copie.db`. La source est lue sans modification ; un second passage identique est idempotent et les conflits annulent la transaction. Le mode SQLite sans DATABASE_URL est conservé pour la compatibilité, mais n'est pas adapté aux réplicas partagés ni à la compensation PostgreSQL.

## Kubernetes, HPA et NGINX

Pour un cluster existant, préparer les dépendances externes et les Secrets : shipping-database (database-url), shipping-auth (public.pem), shipping-orders-client (ca.crt/tls.crt/tls.key) et shipping-brokers (rabbitmq-url). Adapter les DNS et ports à l'infrastructure réelle.

```bash
kubectl apply -f k8s/deployment.yaml -f k8s/service.yaml -f k8s/relay.yaml
kubectl apply -f k8s/nginx-hpa.yaml -f k8s/hpa.yaml
kubectl get hpa
kubectl top pods
```

HPA : min 1, max 6, CPU cible 70 %, request 200m, limite 500m, mémoire 128Mi/256Mi. Probes startup/liveness/readiness et délai preStop sont définis.
Le chemin NGINX LAB 9 utilise le Service Kubernetes et des connexions amont renouvelées. L'ancien script LAB 7 à trois IP et poids 6:4:3 reste conservé ; ne pas l'utiliser pour les expériences HPA.

Reproduction du cluster kind isolé (installer kind dans .tools/kind.exe selon les instructions officielles) :

```powershell
.tools/kind.exe create cluster --name shipping-lab9 --kubeconfig .tools/kubeconfig
.\.venv\Scripts\python scripts/dev_certs.py secrets/metrics
.\scripts\setup_metrics.ps1 -Python .\.venv\Scripts\python.exe
.tools/kind.exe load docker-image imaneibnchakroune9/shipping-service:3.0 --name shipping-lab9
.\.venv\Scripts\python scripts/deploy_lab9_cluster.py
.\.venv\Scripts\python scripts/run_hpa_experiment.py normal --rps 6 --warmup 75 --observe 240 --cooldown 120
.\.venv\Scripts\python scripts/run_hpa_experiment.py flash --rps 27 --warmup 75 --observe 240 --cooldown 150
```

Adapter les débits au matériel après calibration. Chaque scénario initialise trois Pods avant activation du HPA, puis seuls les contrôleurs décident du nombre. Les scripts bornent la durée et ne font que des lectures de test ; les preuves incluent aussi les échecs observés.
Le script cluster connecte le nœud kind au réseau Docker de test et crée des EndpointSlices vers les dépendances isolées. Les IP doivent être réactualisées en relançant le script si ces conteneurs sont remplacés. Metrics Server approuve le certificat spécifique de ce kubelet de test ; une production doit utiliser une PKI gérée et des certificats renouvelables.

## Image et livrable

```powershell
docker build --platform linux/amd64 --build-arg VCS_REF=<commit-main> -t imaneibnchakroune9/shipping-service:3.0 .
docker push imaneibnchakroune9/shipping-service:3.0
docker pull imaneibnchakroune9/shipping-service:3.0
```

Le label OCI org.opencontainers.image.revision relie l'image au commit. Les COPY explicites excluent tests, rapports, secrets, autres services et Read Model.
`scripts/build_lab9_deliverables.py` prépare le PDF et ZIP depuis les sources suivies Git et les preuves publiques, sans secrets, pour le dossier de soumission choisi. Aucun dépôt Classroom n'est automatique.

Limites : pas de Saga collective complète, TLS/ACL de production pour PostgreSQL et brokers restant à déployer, rotation JWT sans JWKS, cluster de test mono-nœud. Q12 OAuth est non applicable à Shipping ; Q11 couvre les trois scénarios théoriques.
