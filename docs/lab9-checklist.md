# Checklist LAB 9 — Shipping

Sujet lu intégralement : `Downloads/LAB9 - RESILIENCE AND SECURITY OF MICROSERVICES.pdf`, 2 pages, professeur Zouheir BANOU. Aucun format de livraison supplémentaire imposé dans ce sujet.

| Question | Exigence | Validation attendue | État initial |
|---|---|---|---|
| Q1 | Choix HPA/VPA, CPU 20/90 %, réplicas 1/4 | Réponse et calculs | À réaliser |
| Q2 | Manifestes HPA, request 200m, charge normale/flash | Manifestes et scripts | À réaliser |
| Q3 | Mesures et comparaison à la théorie | CPU/réplicas réels, disponibilité | À réaliser |
| Q4 | Public/protégé, claims, durée, décision locale | Matrice des droits | À réaliser |
| Q5 | Auth signe les JWT | Contrat collectif RS256 déjà disponible ; intégration à tester | Collectif |
| Q6 | Frontend/Gateway transmettent, Shipping valide | Tests locaux et bout en bout | À réaliser |
| Q7 | Sans/invalide/expiré/interdit/autorisé | HTTP réel et tests automatisés | À réaliser |
| Q8 | Communications, certificats, confiance | Analyse Shipping | À réaliser |
| Q9 | Une communication mTLS | Shipping → Orders selon contrat collectif | À réaliser |
| Q10 | Certificat valide/absent/non approuvé | Vraies négociations TLS et identité interdite | À réaliser |
| Q11 | Clients, propriétaires, ressources, scopes des trois cas | Réponse théorique | À réaliser |
| Q12 | OAuth du service concerné | Payments/Inventory/Catalog ; aucun scénario Shipping | Non applicable |

## Contraintes transversales

- [x] Dépôt individuel confirmé, main LAB 8 `de0e5e9` ; branche `feat/lab9-shipping` créée depuis main à jour.
- [x] Dernier main collectif inspecté en lecture seule : `73a76dc` ; contrat Auth RS256, iss auth-service, aud msoa-api, roles CUSTOMER/ADMIN, exp/iat/sub.
- [x] Contrat Orders : mTLS 8444, SAN DNS shipping autorisé pour lecture et statuts SHIPPED/DELIVERED ; propriété fournie par userId.
- [ ] Préserver LAB 4–8 et CQRS séparé ; non-régression.
- [ ] Capturer les preuves réelles, distinguer mocks et services réels.
- [ ] Aucun secret/clé privée/JWT/base/cache dans Git, image ou archive.
- [ ] Commits progressifs, push, PR individuelle, merge sans squash après validation.
- [ ] Image 3.0 liée au commit main, push/pull public, digest amd64.
- [ ] Rapport PDF et ZIP validés, Bureau OneDrive ; aucune soumission automatique.
