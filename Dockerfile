# shipping service - Lab 6
# python:3.12-slim: same Python version as our local .venv (3.12),
# Debian-based so confluent-kafka can install from prebuilt wheels,
# and much smaller than python:3.12 (no compilers, no docs).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1     PYTHONUNBUFFERED=1

WORKDIR /app

# Dependencies first: this layer stays cached as long as requirements.txt
# does not change, so editing the code does not reinstall everything.
COPY requirements.txt .
RUN pip install --no-cache-dir --retries 10 --timeout 60 -r requirements.txt

# Application code (see .dockerignore for what is left out).
COPY main.py routes.py schemas.py database.py shipping_service.py consumer.py events.py saga.py outbox.py outbox_worker.py migrate_sqlite.py security.py orders_client.py ./
COPY db/*.sql ./db/

ARG VCS_REF
LABEL org.opencontainers.image.source="https://github.com/ima-cs/shipping-microservice" \
      org.opencontainers.image.revision=$VCS_REF \
      org.opencontainers.image.version="3.0"

EXPOSE 8086

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8086"]
