> Archive du d?p?t collectif : les chemins et commandes historiques ci-dessous correspondent au monorepo. Voir le README principal pour les commandes adapt?es. [Version originale](https://github.com/DOUAEM449/MSOA-E-com-Microservices/tree/feat/lab7-shipping/docs).

# LAB 7 — Shipping, Q2 à Q7

Référence lue intégralement le 16 décembre 2026, les trois pages du sujet de Zouheir BANOU disponibles localement sous `docs/LAB7.pdf`. Le chemin annoncé `docs/lab7-reference/LAB7.pdf` était absent. Les choix suivent [les conventions communes](https://github.com/DOUAEM449/MSOA-E-com-Microservices/blob/feat/lab7-shipping/docs/../k8s/README.md).

## Résultats locaux

* `kubectl config get-contexts` donne [une liste vide](https://github.com/DOUAEM449/MSOA-E-com-Microservices/blob/feat/lab7-shipping/docs/lab7-evidence/shipping/contexts.txt). `kubectl get nodes --request-timeout=5s` échoue sur localhost:8080. `docker version` ne trouve pas le moteur Linux. Aucun déploiement, nombre de Pods, échange réel avec une dépendance ou résultat de panne n'a pu être observé.
* Depuis `services/shipping`, `../../.venv/Scripts/python -B -m pytest -v --disable-warnings -p no:cacheprovider tests` donne [10 tests et 6 sous-tests réussis](https://github.com/DOUAEM449/MSOA-E-com-Microservices/blob/feat/lab7-shipping/docs/lab7-evidence/shipping/pytest.txt) avec un avertissement de dépréciation Starlette/httpx. Le premier essai avec unittest depuis la racine échouait sur l'import de events. Ces tests isolent les dépendances externes.
* [Validation hors cluster](https://github.com/DOUAEM449/MSOA-E-com-Microservices/blob/feat/lab7-shipping/docs/lab7-evidence/shipping/validation.txt) par PyYAML et jsonschema contre les schémas stricts Kubernetes v1.32.0 de yannh/kubernetes-json-schema. Les quatre objets YAML et la structure de la ConfigMap générée passent. Le test Python de render vérifie les poids et le rejet d'un ensemble avec un Pod en suppression. Les IP de test sont fictives. La syntaxe effective de NGINX reste à vérifier avec nginx -t.

Les commandes PowerShell qui suivent sont à exécuter depuis la racine dans le contexte du LAB. Elles constituent le protocole restant, sans résultats présumés.

## Q2 — [Deployment](https://github.com/DOUAEM449/MSOA-E-com-Microservices/blob/feat/lab7-shipping/docs/../services/shipping/k8s/deployment.yaml)

**a–e.** Le Deployment `apps/v1` nommé `shipping-service` pilote un ReplicaSet qui maintient `spec.replicas: 3`. Son sélecteur et le modèle des Pods portent `app: shipping`. Chaque conteneur `shipping` lance l'image LAB 6 `imaneibnchakroune9/shipping-service:1.0` avec Uvicorn sur 0.0.0.0:8086. Les autres Pods peuvent répondre pendant un remplacement. Un cluster à un seul nœud reste vulnérable à la perte du nœud.

**f.** ORDERS_URL pointe sur http://orders:8084, KAFKA_BOOTSTRAP_SERVERS sur kafka:9092 et KAFKA_TOPIC sur ecommerce-events. RABBITMQ_URL vaut `amqp://rabbitmq:5672/%2F`. Vérification locale avec pika.URLParameters effectuée pour le vhost / et les identifiants par défaut de Pika. Confirmer leur acceptation par le broker du LAB. Pour un compte spécifique, injecter l'URL depuis un Secret. La readiness sonde /health toutes les 5 s après initialisation de SQLite. La liveness commence après 15 s puis vérifie HTTP toutes les 10 s. Cette route renvoie UP indépendamment des brokers et d'Orders, ce qui évite des redémarrages en cascade mais impose de contrôler les flux séparément.

**g–h.** Dans deployment.yaml, 100m CPU et 128Mi réservés par Pod pour une API surtout en attente d'E/S avec un thread Pika et les tampons Kafka. Les limites de 500m et 256Mi laissent de la marge aux pointes et bornent la consommation. Avec NGINX, le régime stable demande 350m et 416Mi, hors infrastructure et Pods temporaires de mise à jour. Ce sont des hypothèses de départ inspirées d'Orders. Vérifier la capacité disponible, puis mesurer au repos et sous charge avec `kubectl top pods -l app=shipping` si Metrics Server est disponible. Surveiller les OOM et la latence avant ajustement.

### État et messages

Le Dockerfile copie les scripts SQL et .dockerignore exclut les bases. Chaque conteneur initialise /app/db/shipping.db depuis schema.sql et seed.sql. Monter un volume vide sur /app/db masquerait aussi ces scripts. Aucun fichier partagé sans validation des verrous et du stockage. SQLite sérialise les écritures et UNIQUE(order_id) ne déduplique que dans une base. Après un POST, un autre Pod peut répondre 404 ou recréer l'expédition. Le remplacement du conteneur perd ses écritures locales. La démonstration porte donc sur la disponibilité HTTP. Pour garantir la cohérence, faire valider une base transactionnelle réseau dédiée à Shipping avec unicité globale et migration de l'application. L'affinité HTTP seule ne couvre ni la panne ni les messages.

Chaque processus ouvre un consommateur concurrent de la file durable shipping_requests, prefetch 1 et ACK manuel. Un message va à un seul consommateur à la fois. Une fermeture avant ACK autorise une redistribution, potentiellement vers une autre base après une première écriture. Les messages invalides sont rejetés sans remise en file. Shipping est uniquement **producteur Kafka**. Chaque processus peut publier ShipmentCreated et ShipmentStatusChanged. L'envoi asynchrone et le flush à l'arrêt ne rendent pas atomiques SQLite, ACK et Kafka. Des pertes ou doublons restent possibles. Envisager une outbox transactionnelle et des destinataires idempotents avec l'équipe.

## Q3 — [Service](https://github.com/DOUAEM449/MSOA-E-com-Microservices/blob/feat/lab7-shipping/docs/../services/shipping/k8s/service.yaml)

**a–f.** Le Service v1 `shipping`, type ClusterIP, fournit un nom DNS stable dans le namespace et un accès interne TCP 8086 vers targetPort 8086. Son sélecteur app=shipping exclut NGINX. Kubernetes actualise les EndpointSlices et dirige les nouvelles connexions vers des Pods prêts. Les clients existants et la Gateway gardent leur chemin interne. Seul le proxy de démonstration utilise un NodePort.

## Q4 — Déploiement et REST

**a–c.** Vérifier le namespace et les ressources des dépendances sans les modifier. Comparer les trois Pods Running et Ready aux colonnes DESIRED, READY et AVAILABLE du Deployment et aux adresses des EndpointSlices.

```powershell
$k = 'services/shipping/k8s'
kubectl config current-context
kubectl get nodes
kubectl get svc orders rabbitmq kafka
kubectl apply -f "$k/deployment.yaml" -f "$k/service.yaml"
kubectl rollout status deployment/shipping-service --timeout=120s
kubectl get deployments,pods,services
kubectl get pods -l app=shipping -o wide
kubectl get endpointslices -l kubernetes.io/service-name=shipping
kubectl port-forward svc/shipping 18086:8086
```

**d.** Dans un deuxième terminal, le tunnel garde un seul Pod. Utiliser une commande de test PAID sans expédition et conserver le même tunnel pour les écritures.

```powershell
$base = 'http://127.0.0.1:18086'
Invoke-RestMethod "$base/health"
Invoke-RestMethod "$base/api/shipments"
Invoke-RestMethod "$base/api/shipments/order/order-demo-001"
$id = Read-Host 'Commande PAID de test'
$body = @{orderId=$id; address=@{name='Lab';address='Rue Test';city='Rabat'}} | ConvertTo-Json
$s = Invoke-RestMethod "$base/api/shipments" -Method Post -ContentType application/json -Body $body
Invoke-RestMethod "$base/api/shipments/order/$id"
Invoke-RestMethod "$base/api/shipments/$($s.id)/status" -Method Patch -ContentType application/json -Body '{"status":"SHIPPED"}'
kubectl logs -l app=shipping --prefix --tail=100
```

Contrôler dans Orders le GET de validation puis le passage à SHIPPED via /api/orders/{id}/status. Pour RabbitMQ, déclencher des paiements de test distincts via Payments, vérifier trois consommateurs sur shipping_requests dans l'interface du broker et corréler chaque orderId aux ACK des Pods. Pour Kafka, lire ecommerce-events avec un groupe de test indépendant et retrouver les deux types d'événements pour la commande. Une réponse HTTP seule ne prouve pas la livraison.

## Q5 — [NGINX](https://github.com/DOUAEM449/MSOA-E-com-Microservices/blob/feat/lab7-shipping/docs/../services/shipping/k8s/nginx.conf)

**a–b.** Le round robin pondéré représente les capacités inégales des machines. Comme Auth et Orders, on simule E, D et C avec 24, 16 et 12 cœurs divisés par quatre, soit 6, 4 et 3 requêtes sur 13. La RAM suit les mêmes proportions. Ces poids illustrent le sujet sur trois Pods locaux de limites identiques. Le classement par nom rend l'affectation reproductible sans prétendre mesurer les nœuds. En production il faudrait la calibrer sur les débits observés.

## Q6 — Intégration et mesure

**a–c.** [configure_nginx.py](https://github.com/DOUAEM449/MSOA-E-com-Microservices/blob/feat/lab7-shipping/docs/../services/shipping/k8s/configure_nginx.py) lit les IP des trois Pods prêts, affiche les associations, remplit nginx.conf puis applique la ConfigMap `shipping-nginx-conf` et [nginx.yaml](https://github.com/DOUAEM449/MSOA-E-com-Microservices/blob/feat/lab7-shipping/docs/../services/shipping/k8s/nginx.yaml). Passer par le script pour renseigner le hash de configuration. Le Deployment shipping-nginx monte le fichier dans nginx:1.27-alpine. Le Service shipping-nginx expose le port 80 sur 30086 selon le plan 300 + 86. Vérifier sa disponibilité réelle avant application. NGINX agit en reverse proxy vers les IP directement pour maîtriser les poids. Un upstream unique shipping:8086 déléguerait le choix à Kubernetes.

```powershell
kubectl get svc -A -o wide | Select-String '30086'
kubectl get pods -l app=shipping -o wide
python services/shipping/k8s/configure_nginx.py
kubectl exec deployment/shipping-nginx -- nginx -t
kubectl get svc shipping-nginx
kubectl port-forward svc/shipping-nginx 18080:80
```

**d.** Dans un autre terminal, utiliser le tunnel si le NodePort est inaccessible depuis Windows. X-Upstream est réservé au LAB. Sur 130 réponses sans autre trafic ni échec, on attend 60/40/30. Comparer aux logs et relever séparément les erreurs et les tentatives multiples.

```powershell
function Measure-ShippingDistribution {
    1..130 | ForEach-Object {
        try {
            $r = Invoke-WebRequest http://127.0.0.1:18080/health -UseBasicParsing -TimeoutSec 5
            "$($r.StatusCode) $($r.Headers['X-Upstream'])"
        } catch { "ERROR $_" }
    } | Group-Object | Select-Object Count,Name
}
Measure-ShippingDistribution
kubectl logs deployment/shipping-nginx --tail=130
```

## Q7 — Panne et réconciliation

**a–d.** Attendre trois Pods prêts avant de choisir la victime. Lancer la mesure dans un autre terminal pendant la suppression pour vérifier les réponses des survivants. Comparer ensuite les noms, UID et IP avant et après.

```powershell
kubectl get deployment shipping-service
$before = (kubectl get pods -l app=shipping -o json | ConvertFrom-Json).items
$before | ForEach-Object { "$($_.metadata.name) $($_.metadata.uid) $($_.status.podIP)" }
kubectl delete pod $before[0].metadata.name --wait=false
kubectl get pods -l app=shipping -o wide --watch
# Ctrl+C après stabilisation
kubectl get deployment shipping-service
kubectl get pods -l app=shipping -o custom-columns=NAME:.metadata.name,UID:.metadata.uid,IP:.status.podIP
Measure-ShippingDistribution
```

**e.** Le ReplicaSet doit recréer un Pod pour revenir à trois. Le remplaçant a un nouvel UID, généralement un nouveau nom et parfois la même IP. Le Service actualise ses destinations. NGINX garde les anciennes IP et peut réessayer sur les deux survivants, produire des erreurs ou viser une IP réattribuée. Si l'IP est réutilisée par le remplaçant, la distribution peut sembler intacte. Mesurer avant correction. Relancer le script Q6, qui déclenche un renouvellement du proxy si le fichier monté par subPath change. Rouvrir le tunnel NGINX et répéter la mesure. À terme, automatiser cette synchronisation depuis les EndpointSlices si les poids individuels doivent être conservés.
