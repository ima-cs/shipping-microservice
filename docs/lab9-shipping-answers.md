# LAB 9 — Résilience et sécurité des microservices

**Imane Ibnchakroune — Microservice Shipping**  
Master Big Data & Data Science — Microservice-oriented Architectures  
Professeur : Zouheir BANOU — 30 décembre 2026

## Introduction et périmètre

Le LAB 9 réutilise les LAB 4 à 8. Shipping conserve FastAPI sur 8086, PostgreSQL, la migration SQLite, l'idempotence par commande, RabbitMQ avec ACK manuel après commit, les événements Kafka avec outbox, la compensation locale Saga et les déploiements Kubernetes/NGINX. Le prototype CQRS indépendant reste conservé dans les sources et preuves, sans être copié dans l'image Shipping.

Le sujet officiel comporte deux pages et douze questions. Il impose la collaboration au niveau applicatif, sans format de rapport spécifique. Le dépôt individuel part du commit LAB 8 `de0e5e9`. Les contrats communs ont été vérifiés sur le main collectif `73a76dc`, sans modifier les contributions des autres étudiants. Auth, Orders et Gateway utilisés dans l'intégration sont leurs vrais codes de ce commit, construits séparément ; ils ne sont pas des mocks et ne sont pas embarqués dans Shipping.

## Problem 1 — Adaptation à la charge

### Q1 — Stratégie et calculs

Le HPA augmente ou réduit le nombre de Pods ; le VPA ajuste les ressources demandées par chaque Pod et peut entraîner leur recréation. Shipping se prête au HPA : les données persistantes et l'unicité sont dans PostgreSQL, et les consommateurs RabbitMQ partagent une queue avec prélecture 1. Ajouter des Pods augmente la capacité HTTP et le nombre de consommateurs, sans déplacer des bases SQLite locales.

HPA seul est retenu pour les ventes flash temporaires, de 20 h à 22 h. Le VPA reste utile en recommandation. Utiliser simultanément HPA et VPA sur le CPU introduirait une interaction : le VPA changerait la request qui sert de dénominateur au HPA. Une stratégie combinée exige des métriques différentes et une validation préalable.

| Situation | CPU par Pod | Request | Utilisation | Réplicas théoriques depuis 3 |
|---|---|---|---|---|
| Normale | 40m | 200m | 40 / 200 × 100 = 20 % | ceil(3 × 20 / 70) = 1 |
| Vente flash | 180m | 200m | 180 / 200 × 100 = 90 % | ceil(3 × 90 / 70) = 4 |

Formule : `desiredReplicas = ceil(currentReplicas × currentMetric / desiredMetric)`, bornée entre 1 et 6. La cible de 70 % laisse une marge de démarrage. Le contrôleur tient compte de la tolérance, des mesures manquantes, des Pods non prêts et de la fenêtre de stabilisation ; ce n'est pas une règle instantanée. Après redistribution d'une charge totale constante, le CPU par Pod change : 120m au total sur un Pod représente 60 %, et 540m sur quatre Pods représente 67,5 %. Les valeurs 20/90 % ne restent donc pas constantes pendant le scaling.

### Q2 — Kubernetes et disponibilité

`k8s/hpa.yaml` utilise autoscaling/v2, cible shipping-service, min 1, max 6, averageUtilization 70 et stabilisation descendante 60 s pour l'expérience. La request CPU est 200m, la limite 500m, la mémoire demandée 128Mi et la limite 256Mi. La marge CPU permet les pointes sans monopoliser le nœud ; la mémoire dépasse largement l'empreinte observée au repos mais doit être réévaluée en production.

`/health` est une sonde de processus publique minimale. `/ready` vérifie une vraie connexion SQL par SELECT 1 et renvoie 503 sans détail interne si la base est indisponible. Une startupProbe protège le démarrage ; preStop attend cinq secondes pour laisser le routage retirer un Pod avant l'arrêt. La durée de terminaison Kubernetes par défaut reste 30 s.

Tous les réplicas utilisent le même PostgreSQL. La contrainte UNIQUE(order_id) et ON CONFLICT protègent les créations concurrentes ; l'inbox Saga déduplique messageId. RabbitMQ distribue les messages entre consommateurs, avec ACK après persistance et redélivrance si un consommateur disparaît. Le relay d'outbox séparé utilise les verrous PostgreSQL SKIP LOCKED ; Kafka reste au moins une fois, avec déduplication eventId côté consommateur.

La configuration LAB 7 à IP de Pods et poids 6:4:3 est conservée sans altération dans nginx.conf/configure_nginx.py. Pour le HPA, `k8s/nginx-hpa.yaml` vise le Service ClusterIP shipping ; Kubernetes actualise ses EndpointSlices. NGINX ouvre une connexion amont par requête, pour que les nouveaux Pods reçoivent effectivement du trafic. Aucune IP de Pod ni hypothèse de trois réplicas n'est utilisée dans ce chemin.

### Q3 — Protocole expérimental et résultats

Le kubeconfig initial de Docker Desktop n'avait aucun contexte. Un cluster kind isolé `shipping-lab9` a été créé avec son propre `.tools/kubeconfig`, Kubernetes v1.37.0, sans modifier le kubeconfig utilisateur. Metrics Server v0.9.2 fonctionne avec vérification TLS du kubelet et de l'API agrégée. La CA/certificat kubelet sont approuvés explicitement ; aucun paramètre kubelet-insecure-tls n'est utilisé dans la configuration finale.

Le namespace shipping-lab9 exécute Shipping, son relay et NGINX. Les dépendances de test réelles restent des conteneurs Docker externes, accessibles par Services et EndpointSlices explicites. Les Secrets Kubernetes sont créés à l'exécution ; les certificats privés ne sont jamais versionnés.

`scripts/hpa_load.py` envoie uniquement des lectures GET /api/shipments avec un JWT ADMIN obtenu du vrai Auth de test. Le débit et la durée sont bornés ; aucun achat, paiement ni création massive n'est effectué. `scripts/run_hpa_experiment.py` commence chaque scénario à trois réplicas, chauffe le service sans HPA, applique ensuite le HPA, relève les métriques toutes les quinze secondes environ et observe la descente après arrêt de la charge. Aucun changement manuel du nombre de réplicas n'intervient après activation du HPA dans un scénario.

Les résultats expérimentaux, débits exacts, erreurs HTTP et décisions HPA figurent dans `docs/lab9-evidence/shipping/hpa-*.json`, `hpa-*-load.txt` et `hpa-*-events.txt`. La calibration est conservée comme telle et n'est pas présentée comme une expérience HPA.

| Scénario | Débit demandé | Derniers CPU initiaux | Réplicas observés | Résultats HTTP |
|---|---|---|---|---|
| Normal, 315 s | 6/s | 18,3 ; 24,4 ; 24,6 % | 3 → 1 | 1 890 succès, aucune erreur |
| Flash, 315 s | 27/s | 79,1 ; 101,9 ; 93,8 % | 3 → 5 → 4 → 3 → 1 | 7 313 succès ; 212 erreurs transport et 84 réponses 502 sur 7 609 |

La baisse normale est observée environ 63 secondes après le premier relevé HPA, conformément à la stabilisation de 60 s. En flash, la mesure utilisée au premier calcul HPA vaut 100 %, donc ceil(3 × 100 / 70) = 5 : l'écart avec les quatre Pods théoriques n'est pas une erreur de formule. Le scénario flash atteint ensuite quatre Pods puis redescend ; après arrêt de la charge il revient à un Pod. Les démarrages, la variabilité du coût des requêtes et les métriques retardées expliquent les oscillations possibles.
Le premier essai flash, conservé séparément, a atteint six Pods et subi une interruption de relevés par l'API Windows. Le second a été observé via l'API locale du nœud, avec TLS vérifié. Les 296 erreurs du second essai (3,89 %) empêchent de revendiquer une disponibilité parfaite sous forte charge. Les limites du PC partagé et les indisponibilités Metrics Server sont consignées, sans attribuer toutes les erreurs à une cause non démontrée.
Un échantillon brut avec cpuMillicores vide signifie absence de métrique, pas CPU nul ; le visualiseur affiche N/A. Le script a été corrigé pour écrire null dans ce cas, en conservant les données brutes initiales.

## Problem 2 — JWT et autorisation

### Q4 — Politique d'accès

| Endpoint | Accès | Règle |
|---|---|---|
| GET /health | Public | État minimal du processus |
| GET /ready | Public | READY/NOT_READY uniquement, aucun identifiant SQL |
| GET /docs, /redoc, /openapi.json | Public | Schémas API ; aucune donnée métier |
| GET /api/shipments | ADMIN | Liste globale contenant les adresses des clients |
| GET /api/shipments/order/{orderId} | CUSTOMER propriétaire ou ADMIN | Propriété vérifiée par Orders.userId |
| POST /api/shipments | CUSTOMER propriétaire ou ADMIN | Ownership vérifiée avant même une réponse idempotente ; Orders confirme PAID pour une nouvelle expédition |
| PATCH /api/shipments/{id}/status | ADMIN | Un client ne peut pas déclarer lui-même son colis livré |
| ShipmentRequested / ShipmentCancelRequested | Canal RabbitMQ interne | Identité du broker par identifiants configurés, queue durable et contrats de message ; pas d'endpoint HTTP Saga public ajouté |

L'authentification établit l'identité, l'autorisation décide si cette identité peut effectuer l'action sur cette ressource. Un JWT CUSTOMER valide n'autorise donc ni la liste globale ni l'accès à la commande d'un autre client. Si Orders est indisponible, ne retourne pas userId, ou retourne un autre utilisateur, Shipping refuse l'accès (403) ; il ne déduit jamais la propriété d'un simple header ou de l'adresse de livraison.

Claims obligatoires : sub (identifiant), iss=auth-service, aud=msoa-api, iat et exp. Le claim role doit être CUSTOMER ou ADMIN. nbf, s'il est présent, est vérifié. Le contrat Auth fixe la validité utilisateur à 30 minutes et partenaire à 15 minutes, avec tolérance d'horloge de 10 secondes. Les scopes OAuth de partenaires ne donnent aucun droit Shipping : ce LAB ne définit pas de scénario partenaire sur les expéditions.

RS256 est fixé côté serveur ; l'algorithme annoncé par le token ne choisit jamais le validateur. La clé RSA publique doit faire au moins 2048 bits. Auth seul possède la clé privée ; Shipping charge la clé publique montée via JWT_PUBLIC_KEY_FILE et refuse de démarrer sans elle. Signature, algorithme, dates, émetteur et audience sont vérifiés par PyJWT ; aucun appel à Auth n'est fait par requête. La rotation exige le montage d'une nouvelle clé et le redémarrage coordonné des validateurs ; JWKS et révocation immédiate ne sont pas implémentés.

### Q5 — Auth (contribution collective)

Le vrai Auth du main collectif signe déjà RS256 dans tokens.py et valide sa paire de clés au démarrage. Shipping réutilise exactement ses claims et rôles ; aucune modification du service d'un autre étudiant n'était nécessaire. Des comptes de test ont été enregistrés et authentifiés auprès de ce vrai code avec PostgreSQL. Les JWT obtenus restent uniquement en mémoire ou dans secrets/ ignoré, jamais dans les preuves ni le rapport.

### Q6 — Transmission et décisions locales

Le frontend collectif transmet Authorization: Bearer ; Gateway préserve cet en-tête. La route Shipping du registre Gateway de test est enregistrée avec X-Registry-Token, sans modification du code Gateway. Shipping applique ses dépendances de sécurité FastAPI sur ses propres endpoints ; contacter directement 8086 conserve les mêmes règles. Le JWT n'est ni envoyé en query string ni remplacé par un X-Role. Les accès Orders internes utilisent le certificat Shipping, séparément de l'identité du client dont on contrôle la propriété.

### Q7 — Résultats de sécurité

Tests unitaires : refus de l'absence, texte malformé, expiration, mauvaise signature, issuer, audience, nbf futur, exp manquant, algorithme non autorisé et sub vide. Tests des rôles, propriété, propriété non vérifiable, permissions insuffisantes et absence de clé publique.

Les vrais appels HTTP, directement et via Gateway, confirment 401 pour token absent/malformé/expiré/signature/issuer/audience incorrects ; 403 pour CUSTOMER sur la liste globale ou pour un autre propriétaire ; 200 pour ADMIN et pour le propriétaire autorisé. Une création concurrente avec un vrai JWT Auth donne 201 et 200 pour le même identifiant, puis les trois transitions donnent 200 en conservant la synchronisation Orders. Les tokens de test volontairement invalides sont signés localement uniquement pour vérifier les refus, sans être présentés comme des tokens émis par Auth.

## Problem 3 — mTLS interne

### Q8 — Risques, certificats et confiance

| Liaison | Usage | Protection du LAB 9 |
|---|---|---|
| Gateway → Shipping | Requêtes utilisateur | JWT vérifié localement ; TLS de bord à configurer en production |
| Shipping → Orders | Vérifier existence/PAID/propriété, PATCH SHIPPED/DELIVERED | mTLS avec identité shipping et nom serveur orders |
| Shipping → PostgreSQL | Données personnelles, inbox/outbox | Identifiants et réseau de test isolé ; TLS SQL de production restant |
| Shipping ↔ RabbitMQ | Demandes et compensation | Identifiants broker, ACK et idempotence ; AMQPS/ACL dédiées nécessaires en production |
| Shipping relay → Kafka | Événements | Livraison confirmée ; TLS/SASL/ACL Kafka de production restant |
| Orders/Payments/Saga | Annulation/remboursement collectif | Shipping ne reçoit aucun droit de remboursement Payments |

Sans authentification interne, un service compromis peut usurper un autre appelant ; sans chiffrement, les informations transitent en clair. TLS authentifie le serveur et chiffre le transport ; mTLS exige également un certificat client. Une CA de développement dédiée signe les certificats de chaque service, chacun avec une clé privée distincte et un SAN DNS. La clé publique permet la vérification ; la clé privée reste chez son détenteur. La CA ne doit pas être montée dans les applications avec sa clé de signature.

Une identité approuvée n'est pas une permission universelle : le scénario du sujet décrit Shipping usurpant Orders pour déclencher un remboursement Payments. Il faut donc vérifier le SAN et une politique par opération, pas seulement la signature CA. Le code Orders collectif reconnaît shipping uniquement pour lire et passer SHIPPED/DELIVERED, et refuse PAID ; un certificat catalog signé par la même CA reste interdit.

### Q9 — Implémentation Shipping → Orders

`orders_client.py` crée un SSLContext avec la CA de confiance et charge le certificat et la clé Shipping. HTTPX vérifie la chaîne du serveur et son nom DNS, TLS 1.2 minimum. Aucun verify=False, redirection ou proxy d'environnement n'est accepté pour ces appels. ORDERS_URL=https://orders:8444 et ORDERS_TLS_DIR pointent vers des secrets montés en lecture seule.

Le vrai Orders collectif impose CERT_REQUIRED sur 8444 et extrait les noms SAN depuis le véritable certificat de la connexion. Son port HTTP 8084 conserve la validation JWT et les mêmes règles d'autorisation, donc une requête HTTP anonyme ne contourne pas le mTLS. Le code Orders n'a pas été modifié. Shipping accepte aussi l'architecture de sidecar collective sur une URL HTTP strictement loopback ; le proxy doit alors écouter uniquement sur 127.0.0.1 et établir lui-même le mTLS. Une URL HTTP Orders distante est refusée.

`scripts/dev_certs.py` crée une CA de développement (90 jours), des certificats de services (30 jours) et une paire de clés JWT distincte. Il refuse d'écraser un dossier non vide. Les clés sont sous secrets/ ignoré, montées à l'exécution ; le Dockerfile ne copie que les modules applicatifs et scripts SQL nécessaires. En production : CA gérée, rotation, révocation, protection des Secrets Kubernetes par RBAC/chiffrement, ACL broker et contrôle réseau.

### Q10 — Résultats TLS réels

| Test vers le vrai Orders | Résultat |
|---|---|
| Certificat Shipping signé par la CA approuvée | HTTP 200 |
| Sans certificat client | Échec de transport/négociation TLS |
| Certificat Shipping signé par une autre CA | Échec de transport/négociation TLS |
| Mauvaise identité serveur (adresse IP absente du SAN) | Échec TLS côté client |
| Certificat Catalog approuvé mais non autorisé | HTTP 403 |
| Certificat Shipping essayant de passer une commande à PAID | HTTP 403 |

Les tests sont exécutés avec HTTPX/OpenSSL, depuis un conteneur client isolé qui monte les certificats uniquement pour les essais. Les logs ne contiennent ni clé ni token. L'intégration avec le vrai Orders a été exécutée ; la Saga complète Orders/Payments/Inventory n'a pas été exécutée et ne peut pas être déclarée validée.

## Problem 4 — OAuth 2.0

### Q11 — Scénarios et moindre privilège

| Scénario | Client | Propriétaire et ressources | Serveur de ressources | Scopes et restrictions |
|---|---|---|---|---|
| Comptable externe | Logiciel comptable | Entreprise e-commerce, paiements et transactions | Payments | payments:read, lecture seule, aucune création ni remboursement, période/données minimisées |
| Gestion de stock | Système tiers automatique | Entreprise e-commerce, quantités de stock | Inventory | inventory:read et inventory:update ; aucune commande, réservation ni paiement |
| Fournisseurs | Application du fournisseur | Fournisseur pour son catalogue délégué, sous contrôle de la plateforme | Catalog | catalog:read/create/update, uniquement les produits liés à son supplierId fiable ; aucun accès aux produits d'un concurrent |

Auth est le serveur d'autorisation : il authentifie les clients partenaires, limite les scopes accordés et émet des access tokens courts. Les APIs sont des serveurs de ressources et contrôlent à la fois scopes et ownership. Un scope catalog:update ne prouve pas à lui seul la propriété d'un produit. Aucun identifiant ADMIN interne n'est partagé.

Client Credentials convient au logiciel comptable et au système de stock s'ils agissent sans utilisateur connecté, avec des autorisations attribuées au client confidentiel. Il n'y a alors aucune délégation interactive ni refresh token nécessaire : le client demande un nouveau token avec son identité propre. Pour un portail fournisseur interactif ou une délégation du comptable par un utilisateur, Authorization Code avec PKCE est adapté : redirection vers Auth, consentement et authentification humaine, code bref et vérification code_verifier/code_challenge. Un frontend public ne doit pas stocker de client secret. Les droits de fournisseur doivent rester liés à une identité fiable, quel que soit le flux.

Le contrat collectif implémente Client Credentials sur POST /api/auth/oauth/token, JWT 15 minutes avec scope. Authorization Code/PKCE est décrit comme choix de conception pour la variante interactive ; il n'est pas présenté comme déjà implémenté par le groupe. HTTPS est requis en exploitation, avec audience, expiration, scopes minimaux et secrets partenaires gérés hors Git.

### Q12 — Non applicable à Shipping

Les trois scénarios du sujet concernent Payments, Inventory et Catalog. Shipping n'implémente donc aucun autre microservice ni faux scénario OAuth pour remplir Q12. Sa contribution est la matrice de Q11 et le refus des JWT de partenaires dépourvus de rôle Shipping autorisé. L'implémentation et les preuves OAuth sur les trois APIs concernées relèvent des membres responsables.

## Non-régression et limites

Les tests automatiques LAB 4–8 restent exécutés ; leurs contrôles métier HTTP utilisent explicitement une identité ADMIN de test injectée uniquement par pytest. Les tests LAB 9 utilisent de vrais JWT et ne bénéficient pas de cette substitution. PostgreSQL, Auth, Orders, Gateway, RabbitMQ, Kafka et le cluster kind utilisés en intégration sont réels. Seules les données de commandes PAID sont préparées directement dans la base Orders isolée, sans prétendre avoir exécuté un paiement ou le checkout collectif.

La transmission HTTP de bord, les brokers et PostgreSQL ne sont pas intégralement chiffrés dans ce lab ; le lien sélectionné mTLS est Shipping → Orders. Le PC partage ses ressources avec d'autres conteneurs, les chiffres HPA sont des observations locales, et le minimum d'un Pod n'assure pas la haute disponibilité. Les snapshots CQRS et les mécanismes Saga sont conservés ; le Read Model doit être soumis séparément s'il devient un service autonome.

## Conclusion et liens

La contribution Shipping ajoute un autoscaling piloté par métriques réelles, une validation JWT locale conforme au contrat collectif, un contrôle de propriété et un transport Orders authentifié par certificat. Les limites collectives et de production sont distinguées des tests réellement exécutés.

- GitHub : https://github.com/ima-cs/shipping-microservice
- Image LAB 9 : imaneibnchakroune9/shipping-service:3.0
- Docker Hub : https://hub.docker.com/r/imaneibnchakroune9/shipping-service/tags?name=3.0
- Sources de référence : [HPA Kubernetes](https://kubernetes.io/docs/concepts/workloads/autoscaling/horizontal-pod-autoscale/), [SSL HTTPX](https://www.python-httpx.org/advanced/ssl/), [kind](https://kind.sigs.k8s.io/docs/user/quick-start/).
