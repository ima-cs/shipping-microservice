# LAB 8 — Data Management in Microservices

## Introduction et architecture initiale
Shipping gère les expéditions du projet collectif. L'API FastAPI applique la validation métier ; SQLite stockait les lignes localement, Payments publiait ShipmentRequested dans RabbitMQ, Shipping consultait Orders en HTTP et produisait des événements Kafka. Les réplicas LAB 7 avaient chacun une base indépendante : l'unicité par commande n'était donc pas globale. Ce travail garde les contrats existants et étudie une base réseau commune.

## Problème 1 — Adopting a new database technology

### Q1 — Stratégie de réplication
Un leader unique pour les écritures convient à Shipping : les créations et transitions passent par le même arbitre et les contraintes UNIQUE restent applicables. Des réplicas en lecture ou de secours peuvent suivre ce leader. La promotion nécessite un gestionnaire de bascule et la prévention de deux leaders concurrents ; PostgreSQL seul ne fournit pas une haute disponibilité complète. Le conteneur utilisé ici est un unique serveur, sans réplique.

### Q2 — Synchrone ou asynchrone
En synchrone, le leader attend l'accusé d'un ou plusieurs serveurs de secours selon la configuration : le risque de perte au basculement diminue, au prix de latence et d'une disponibilité réduite si le quorum attendu disparaît. En asynchrone, l'écriture répond plus vite mais une panne peut perdre des transactions récentes. Pour des créations et changements importants, on privilégie un standby synchrone correctement configuré et un basculement contrôlé ; la lecture analytique peut utiliser une réplique asynchrone. Cette stratégie est une cible, non déployée dans le LAB.

### Q3 — Garanties de cohérence
La création doit respecter une seule expédition par orderId et un tracking unique, même sous concurrence ; les transitions autorisées et l'écriture de l'outbox doivent être atomiques dans PostgreSQL. Une lecture immédiate du leader convient au suivi transactionnel. Les totaux du dashboard et la projection Kafka acceptent un retard temporaire, à condition de surveiller le lag et de pouvoir rejouer les événements. La cohérence entre Orders et Shipping reste distribuée : un appel HTTP et une transaction locale ne forment pas une transaction atomique.

### Q4 — CAP
Lors d'une partition entre nœuds de données, préférer la cohérence des écritures critiques à leur disponibilité : refuser une création si le nœud ne peut plus confirmer son rôle de leader évite deux expéditions pour une commande. Cela exige un protocole de bascule et du fencing ; une instance PostgreSQL seule n'est pas un cluster tolérant aux partitions. Les lectures du dashboard peuvent rester disponibles avec un état ancien, explicitement éventuel.

### Q5 — Choix et compromis
PostgreSQL est retenu : modèle relationnel adapté à une expédition, contraintes et transactions ACID, SQL et accès partagé par les réplicas. MongoDB facilite les documents mais apporte peu pour ce schéma relationnel ; Cassandra privilégie la distribution et la disponibilité avec une modélisation et des garanties plus complexes ; CockroachDB fournit SQL distribué et consensus mais coûte davantage en ressources et exploitation. PostgreSQL ne fournit pas de sharding natif transparent ni de bascule automatique complète ; la réplication, les sauvegardes et la surveillance doivent être configurées. Un PostgreSQL unique reste un point de panne.

### Q6 — PostgreSQL en conteneur
compose.lab8.yaml utilise postgres:16, un volume nommé shipping-pg, pg_isready et un mot de passe fourni par environnement. La commande compose a démarré le conteneur et son volume. Après recréation du conteneur, la ligne shipment-demo-001, order-demo-001, DELIVERED était toujours présente. Un volume local ne remplace ni une sauvegarde ni une réplication. Les identifiants de démonstration ne sont pas des identifiants de production.

### Q7 — Migration SQLite
Le schéma initial comporte id et tracking_number uniques, order_id unique, adresse, statut et timestamps. Le script migrate_sqlite.py lit la source en mode lecture seule, crée le schéma PostgreSQL, préserve toutes les colonnes et réalise l'insertion transactionnelle. Les conflits sur des identifiants identiques mais des données différentes interrompent la transaction ; une relance identique est ignorée. Résultat réel sur la base existante : une ligne source, une ligne insérée dans une base PostgreSQL de test vide, puis zéro insertion et une ligne identique à la relance. La base SQLite originale n'a pas été modifiée. Un événement d'initialisation est ajouté à l'outbox pour toute nouvelle ligne migrée.

### Q8 — Couche d'accès aux données
DATABASE_URL active psycopg et PostgreSQL ; sans cette variable, le mode SQLite des LAB précédents reste utilisable. Les requêtes paramétrées et le contrat REST sont conservés. UNIQUE(order_id) et INSERT ... ON CONFLICT protègent la création concurrente sur une base partagée ; les mises à jour conditionnelles protègent les transitions concurrentes. Le commit regroupe l'écriture métier et son événement outbox. Les appels Orders ne sont pas inclus dans cette transaction : un échec local après un PATCH Orders demeure un cas de réconciliation. Le manifeste Kubernetes LAB 8 est un patch à adapter à une image construite et à un Secret, non un déploiement vérifié.

## Problème 2 — Managing Distributed Transactions

### Q9 — Transactions locales et compensations
Orders crée la commande et contacte Inventory pour réserver le stock ; Inventory expose notamment reserve et release. Payments enregistre le paiement, demande à Orders de passer à PAID et publie ShipmentRequested ; son code existant supprime le paiement local si le PATCH Orders échoue. Shipping vérifie que la commande est payée, crée l'expédition puis met à jour certains statuts Orders. Si une étape échoue après un commit précédent, aucun rollback global automatique n'existe. Libérer une réservation, annuler une commande, rembourser un paiement réellement capturé et annuler une préparation sont des compensations métier distinctes. Le dépôt inspecté ne prouve pas l'existence d'un endpoint public de remboursement : il faut le définir avec Payments et le prestataire avant de promettre cette compensation.

### Q10 — Orchestration ou choreography
L'orchestration par Orders est recommandée pour rendre visibles les étapes, délais, tentatives et compensations d'un processus impliquant quatre services. La choreography reste plus découplée et le flux Payments vers Shipping est déjà événementiel, mais l'état global et les échecs sont plus difficiles à observer. Un orchestrateur durable exige un journal, des délais, des commandes idempotentes et des règles de reprise ; le simple échange actuel de messages ne constitue pas une Saga globale achevée.

### Q11 — Participation Shipping
Le consumer existant reçoit ShipmentRequested, valide le message, vérifie Orders et acquitte après traitement ; la contrainte order_id rend la création idempotente. Un contrat proposé ShipmentCancelRequested contient messageId, orderId et correlationId. En mode PostgreSQL, saga.py enregistre messageId dans une inbox, verrouille l'expédition et annule uniquement PREPARING ; une expédition déjà envoyée ou absente produit ShipmentCancellationRejected. Le résultat ShipmentCancelled ou ShipmentCancellationRejected est écrit dans l'outbox avec causationId et correlationId dans la même transaction. Une redélivrance de la même commande est ignorée ; un échec technique est laissé sans ACK pour nouvelle livraison. Une annulation après expédition demande une procédure de retour, non simulée ici. Tests locaux : succès, refus pour expédition absente et doublon exécutés contre PostgreSQL. Ces tests invoquent la fonction de compensation ; l'échange complet orchestrateur / autres services n'a pas été testé ni implémenté.

## Problème 3 — Querying Data Across Microservices

### Q12 — CQRS et agrégation
Consulter directement les bases des autres services lie le dashboard à leurs schémas internes, droits et disponibilités. CQRS sépare la base d'écriture de projections de lecture spécialisées. Kafka transporte les changements, puis un consumer met à jour un Read Model ; les projections sont éventuellement cohérentes et doivent gérer doublons et reprises. Le dashboard Shipping contient identifiant, commande, statut, ville, tracking et comptages par statut. Un futur tableau collectif peut intégrer les événements documentés d'Orders, Payments et Inventory, sans inventer leurs champs ni lire leurs bases directement.

### Q13 — Événements et outbox
Les créations et transitions, y compris l'annulation, modifient les données du dashboard ; aucune suppression métier Shipping n'est exposée. En mode PostgreSQL, la modification et une ligne outbox contenant eventId, eventType, source, occurredAt, orderId et snapshot métier sont validées dans la même transaction. Le relay sélectionne une ligne verrouillée, publie sur Kafka avec confirmation puis marque la ligne envoyée. Un arrêt après confirmation mais avant marquage peut entraîner une rediffusion : la livraison est au moins une fois, pas exactement une fois. Le Read Model déduplique eventId et utilise sequence pour éviter qu'une ancienne mise à jour écrase une plus récente. Les anciens événements sans snapshot/version sont ignorés par cette projection ; un backfill doit utiliser le script de migration ou une procédure dédiée.

### Q14 — Read Model et endpoint
readmodel.py utilise une base SQLite dédiée persistée dans un volume indépendant de la base transactionnelle. Le consumer Kafka traite les seuls événements Shipping versionnés puis valide son offset après commit de la projection. GET /api/dashboard/shipping expose les expéditions et comptes par statut. Le résultat réel des essais a montré deux expéditions de test CANCELLED. Le Read Model n'agrège pas encore les autres services ; leurs contrats, un système de reprise des messages invalides, une surveillance du lag et une stratégie de reconstruction après perte de projection restent à développer. Un seul processus de projection est prévu pour ce prototype.

## Architecture et fichiers principaux
Flux : Payments → RabbitMQ → Shipping → PostgreSQL (shipments + inbox + outbox) → relay → Kafka → consumer CQRS → SQLite de lecture → dashboard REST. Orders est appelé par Shipping en HTTP ; Inventory et Payments conservent leurs propres bases. Le schéma PostgreSQL est db/postgres.sql ; migrate_sqlite.py migre les lignes ; saga.py traite la compensation ; outbox.py et outbox_worker.py assurent le relais ; readmodel.py porte la projection et son API ; compose.lab8.yaml assemble les conteneurs.

## Exécution et résultats
Depuis le dossier shipping extrait, copier .env.example en .env, choisir POSTGRES_PASSWORD puis exécuter docker compose -f compose.lab8.yaml up -d --build. L'API Shipping écoute sur 127.0.0.1:18086 et le dashboard sur 127.0.0.1:18091/api/dashboard/shipping. Orders doit être accessible séparément pour les créations HTTP réelles. Tests unitaires : python -m pytest -q tests. Le script tests/lab8_integration.py s'exécute dans le conteneur Shipping après copie avec docker cp ; il simule Orders et utilise PostgreSQL et Kafka réels. Les preuves texte sont dans evidence/.

Résultats observés : 11 tests unitaires et 6 sous-tests réussis ; migration d'une ligne puis relance sans doublon ; persistance après recréation PostgreSQL ; création concurrente idempotente, refus d'une transition invalide, compensation et déduplication, publication Kafka et lecture dashboard réussis. Le test Kafka utilise un broker local réel et les tests Saga appellent directement la logique locale. Le système complet Orders/Payments/Inventory, le consumer RabbitMQ réel, plusieurs processus Shipping, la bascule PostgreSQL et Kubernetes ne sont pas validés ici. La création de deux demandes concurrentes dans un processus ne prouve pas à elle seule un essai sur plusieurs instances.

## Limites et conclusion
Le prototype démontre le partage transactionnel PostgreSQL, la migration et un dashboard Shipping alimenté par Kafka. Le déploiement utilise un seul PostgreSQL, sans réplication ni haute disponibilité. Le Read Model peut prendre du retard et son consumer s'arrête sur message mal formé ; une supervision et une file de messages en erreur sont nécessaires. Les écritures PostgreSQL et mises à jour HTTP d'Orders ne sont pas atomiques. L'orchestration globale, le remboursement et l'intégration des événements des autres équipes restent à définir et tester collectivement. Le LAB constitue ainsi une base fonctionnelle locale, avec des limites clairement identifiées avant une intégration de production.

