Shipping 3.0 adds Kubernetes horizontal autoscaling and enforces local JWT validation and resource ownership, including requests that bypass the Gateway. Orders calls now support verified mutual TLS using the existing collective RS256/mTLS contracts.

The contribution preserves PostgreSQL, SQLite migration, RabbitMQ manual acknowledgements, idempotence, Kafka outbox and local Saga compensation. The independent CQRS prototype remains preserved and excluded from the Shipping image. Previous image tags are retained.

Validation:
- 33 tests and 6 subtests pass both on Windows and inside the Linux Shipping image.
- Real collective Auth, Gateway and Orders integration; JWT rejection/permissions/ownership tests and five mTLS trust/identity cases pass.
- Real PostgreSQL persistence, RabbitMQ duplicate requests and local compensation, and Kafka event consumption pass.
- Real kind/metrics-server/NGINX HPA experiments: normal 3→1 with 1,890 successful reads; flash 3→5→4→3→1 with 7,313 successes and 296 recorded errors out of 7,609 requests. High-load availability is a documented limitation, not claimed as perfect.

French answers Q1–Q12, compliance mapping, authentic transcripts/screenshots and reproducible delivery tooling are included. Q12 OAuth implementation is not applicable to Shipping. The full collective Saga, production-wide transport security and high availability remain outside the validated scope. See docs/lab9-shipping-answers.md and docs/lab9-evidence/shipping/README.md.
