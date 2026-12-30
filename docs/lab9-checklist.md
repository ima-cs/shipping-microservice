# Checklist LAB 9 — Shipping

Sujet lu intégralement : `Downloads/LAB9 - RESILIENCE AND SECURITY OF MICROSERVICES.pdf`, 2 pages, professeur Zouheir BANOU. Aucun format de livraison supplémentaire imposé dans ce sujet.

| Question | Exigence | Validation attendue | État initial |
|---|---|---|---|
| Q1 | Choix HPA/VPA, CPU 20/90 %, réplicas 1/4 | Réponse et calculs | Terminé |
| Q2 | Manifestes HPA, request 200m, charge normale/flash | Manifestes et scripts | Terminé, déployé |
| Q3 | Mesures et comparaison à la théorie | CPU/réplicas réels, disponibilité | Réalisé, erreurs flash documentées |
| Q4 | Public/protégé, claims, durée, décision locale | Matrice des droits | Terminé |
| Q5 | Auth signe les JWT | Contrat collectif RS256 ; vraie authentification testée | Collectif validé avec Shipping |
| Q6 | Frontend/Gateway transmettent, Shipping valide | Tests locaux et bout en bout | Terminé, vrai Gateway |
| Q7 | Sans/invalide/expiré/interdit/autorisé | HTTP réel et tests automatisés | Terminé |
| Q8 | Communications, certificats, confiance | Analyse Shipping | Terminé |
| Q9 | Une communication mTLS | Shipping → Orders selon contrat collectif | Terminé, vrai Orders |
| Q10 | Certificat valide/absent/non approuvé | Vraies négociations TLS et identité interdite | Terminé |
| Q11 | Clients, propriétaires, ressources, scopes des trois cas | Réponse théorique | Terminé |
| Q12 | OAuth du service concerné | Payments/Inventory/Catalog ; aucun scénario Shipping | Non applicable |

## Contraintes transversales

- [x] Dépôt individuel confirmé, main LAB 8 `de0e5e9` ; branche `feat/lab9-shipping` créée depuis main à jour.
- [x] Dernier main collectif inspecté en lecture seule : `73a76dc` ; contrat Auth RS256, iss auth-service, aud msoa-api, roles CUSTOMER/ADMIN, exp/iat/sub.
- [x] Contrat Orders : mTLS 8444, SAN DNS shipping autorisé pour lecture et statuts SHIPPED/DELIVERED ; propriété fournie par userId.
- [x] Préserver LAB 4–8 et CQRS séparé ; 33 tests et 6 sous-tests, sur hôte et image Linux.
- [x] Capturer les preuves réelles, distinguer mocks et services réels ; PNG, transcriptions et JSON.
- [x] Image vérifiée par inventaire strict et SHA256 ; aucun secret/clé privée/JWT/base/cache dans les sources à livrer.
- [x] Commits progressifs et push de la branche individuelle ; fusion finale conditionnée aux tests et à l'audit.

## Contrôles de livraison après fusion

La PR, le commit main exact, le digest public, le build/push/pull et les contrôles PDF/ZIP sont renseignés dans le reçu final `release-lab9.json` de l'archive et le rapport final. Ils sont vérifiés après création du commit, afin de ne pas introduire une référence circulaire commit/digest dans les sources. Le ZIP est inspecté et extrait avant remise ; les clés de test restent uniquement sous secrets/ ignoré. Aucune soumission Classroom automatique.
