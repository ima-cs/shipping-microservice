> Archive du d?p?t collectif : les chemins et commandes historiques ci-dessous correspondent au monorepo. Voir le README principal pour les commandes adapt?es. [Version originale](https://github.com/DOUAEM449/MSOA-E-com-Microservices/tree/feat/lab7-shipping/docs).

# LAB 6 — Containerization of Microservices

**Shipping service · Imane Ibnchakroune**

## Part II — Shipping Dockerfile

### 4a. Runtime environment

Shipping runs on CPython 3.12. FastAPI implements the REST API, Uvicorn serves it, Pydantic validates HTTP and message payloads, and HTTPX communicates with Orders. Pika provides the RabbitMQ client and `confluent-kafka` provides the Kafka producer. SQLite is accessed through Python’s standard-library `sqlite3` module and runs inside the container.

Orders validates that a new shipment belongs to a paid order and receives applicable shipment status updates. RabbitMQ carries `ShipmentRequested` messages on the `shipping_requests` queue. Kafka receives `ShipmentCreated` and `ShipmentStatusChanged` events. The HTTP server can start while these network services are unavailable. RabbitMQ consumption requires a reachable broker, and Kafka delivery is best effort.

### 4b. Base image selection

The Debian-based slim image matches the project’s Python minor version and supports the Linux binary wheels used by Shipping’s dependencies, including the Kafka client. It omits the full image’s general-purpose build toolchain and other packages Shipping does not require. The minor-version tag can move to a newer Python 3.12 patch release. An immutable digest would be required to reproduce the exact base image.

### 4c. Base image instruction

```dockerfile
FROM python:3.12-slim
```

### 5a. Application files

The container needs `main.py`, `routes.py`, `schemas.py`, `shipping_service.py`, `consumer.py`, `database.py`, `events.py`, and the SQLite scripts `db/schema.sql` and `db/seed.sql`. The build also needs `requirements.txt`. FastAPI initializes SQLite before starting the consumer. The schema and demo seed are applied in one transaction when the shipments table is absent. Subsequent starts retain the existing data.

### 5b. Build context exclusions

The build context is `services/shipping`. Its `.dockerignore` excludes virtual environments, Python bytecode and caches, tests, evidence, local SQLite databases and their sidecars, environment files, Git metadata, and temporary files. The SQL schema and seed remain in the context. If Docker attaches a new empty named volume at `/app/db`, Docker copies the directory’s SQL inputs into the volume. The application then creates `/app/db/shipping.db` there.

### 5c. Working directory

```dockerfile
WORKDIR /app
```

Docker uses `/app` for relative copy destinations, dependency installation, and the default command. Uvicorn can therefore import `main:app` from the copied application. The resulting database directory matches the mount point defined in Compose.

### 6a. Dependency installation

```dockerfile
RUN pip install --no-cache-dir --retries 10 --timeout 60 -r requirements.txt
```

The retry and timeout options accommodate transient download failures. Disabling pip’s download cache keeps it out of the installed image layer.

### 6b. Dependency layer caching

Docker copies `requirements.txt` before the application source. A change to Python or SQL files can then invalidate the application copy layer while preserving the cached dependency layer. A change to `requirements.txt` invalidates the installation layer. This build cache is independent of pip’s download cache.

### 6c. COPY and RUN instructions

```dockerfile
COPY requirements.txt .
RUN pip install --no-cache-dir --retries 10 --timeout 60 -r requirements.txt
COPY . .
```

The source paths resolve inside `services/shipping`. Pika and `confluent-kafka` are required for the existing messaging features. Shipping communicates with Orders over HTTP and has no gRPC dependency.

### 7a. Container port

```dockerfile
EXPOSE 8086
```

Shipping serves TCP port 8086 in the container.

### 7b. Command

```dockerfile
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8086"]
```

The JSON form runs Uvicorn directly so it can receive Docker’s stop signal. Binding to `0.0.0.0` makes the server reachable through the container’s network interfaces.

### 7c. Port publication

`EXPOSE` documents the container port. Docker needs an explicit mapping such as `-p 8086:8086` or Compose’s `ports: ["8086:8086"]` for host access. The validation used `-p 127.0.0.1::8086` so Docker selected a free loopback host port. Containers on the shared network use the internal port directly, such as `http://shipping:8086`. Inside Shipping, `localhost` refers to Shipping itself.

### 8a. Build requirements

Shipping runs directly from Python source. The Linux image installs its dependencies from wheels and does not need an application compilation step. The first-start SQLite initialization is a runtime operation.

### 8b. Multi-stage build

The Dockerfile uses one stage. With a slim base, prebuilt wheels, and the pip cache disabled, a builder stage would still need to copy the same runtime packages into a compatible Python image. There is no application build output or compiler toolchain to discard.

### 9a. Build

```powershell
docker build -t shipping-service:1.0 services/shipping
```

The build exported and tagged `shipping-service:1.0` for Linux amd64. Docker reported 229,558,183 bytes for the image, and the container reported Python 3.12.16. A rebuild after the SQLite startup change reused the requirements installation layer.

### 9b. Run

A temporary Shipping container was started with a loopback port mapping and a dedicated named volume at `/app/db`. The integration run set `ORDERS_URL=http://orders:8084`, used the Compose RabbitMQ service name on port 5672, and set `KAFKA_BOOTSTRAP_SERVERS=kafka:19092` and `KAFKA_TOPIC=ecommerce-events`. The shared Compose configuration uses those same names on its default network. Its registrar registers Shipping at `http://shipping:8086` with the gateway. The deployment obtains the image from `SHIPPING_IMAGE` in `.env` and uses `shipping-data:/app/db` for persistence.

### 9c. Validation

The Shipping test suite passed with 10 tests and 6 subtests. Both Compose configurations passed `docker compose config -q` with `.env.example`, including the variant with `compose.build.yaml`. Detailed command output is recorded in the [Shipping evidence directory](https://github.com/DOUAEM449/MSOA-E-com-Microservices/blob/feat/lab7-shipping/docs/lab6-evidence/shipping/).

| Environment | Check | Observed result |
|---|---|---|
| Shipping alone | `GET /health` and `GET /api/shipments` | Both returned 200. The list contained the SQLite demo shipment. |
| Shipping alone | Lookup for a missing order and POST with an empty payload | Returned 404 and 400, respectively. |
| Shipping alone | POST for a new shipment while Orders was unavailable | Returned 503. The isolated container could not validate a paid order or consume RabbitMQ messages. |
| Shipping with Orders and brokers | POST for a prepared paid order, then repeat the same POST | Returned 201, then 200 with the same shipment ID. |
| Shipping with Orders and brokers | PATCH through `SHIPPED`, `IN_TRANSIT`, and `DELIVERED` | All three requests returned 200. Orders reported `DELIVERED`. |
| Shipping with Orders and brokers | Publish a `ShipmentRequested` message directly to RabbitMQ for a second paid order | The broker confirmed publication. Shipping persisted and acknowledged the message. The order lookup returned 200 and `PREPARING`. |
| Shipping with Orders and brokers | Recreate Shipping with the same named volume | Both test shipments retained their IDs and statuses. The database still contained a single demo row. |
| Shipping with Orders and brokers | Read `ecommerce-events` using the Kafka consumer | Read two `ShipmentCreated` events and three `ShipmentStatusChanged` events from Shipping, alongside two status events from Orders. |

The integration run used the repository’s Orders service and real RabbitMQ and Kafka brokers on a temporary Docker network. Two paid orders were seeded directly into the temporary Orders database. The test message was sent to RabbitMQ using Pika. A full Compose startup remains the check for gateway registration, routing through the gateway, and the Payments-to-Shipping workflow. All test containers, the test network, and the test volume were removed.

## Part III — Individual publication (10a)

The Docker Hub account is `imaneibnchakroune9`. The validated local image `shipping-service:1.0` was tagged and pushed as `imaneibnchakroune9/shipping-service:1.0`. The publisher can establish the Docker Hub session with `docker login`. The push used the existing Docker Desktop session for that account.

```text
docker login
docker tag shipping-service:1.0 imaneibnchakroune9/shipping-service:1.0
docker push imaneibnchakroune9/shipping-service:1.0
docker pull imaneibnchakroune9/shipping-service:1.0
```

The push completed successfully. Docker Hub confirmed that the [repository](https://hub.docker.com/r/imaneibnchakroune9/shipping-service) is public and that tag `1.0` is available. Team members can run the pull command without signing in. A pull with an empty Docker client configuration returned the same tag digest as the push, `sha256:9393d8ba70047a431fb1ead0975ce59dc039044b6f78e5235100ffaee599f71e`.

An independent anonymous download retrieved the Linux amd64 configuration and all eight image layers directly from the registry and verified their SHA-256 digests. The Compose release setting for the team is `SHIPPING_IMAGE=imaneibnchakroune9/shipping-service:1.0`. See the [publication transcript](https://github.com/DOUAEM449/MSOA-E-com-Microservices/blob/feat/lab7-shipping/docs/lab6-evidence/shipping/publication.txt).
