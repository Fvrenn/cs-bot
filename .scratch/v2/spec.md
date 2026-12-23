Status: ready-for-agent

# V2 : alertes Discord et liste de suivi

## Problem Statement

La V1 montre le cours de mes skins, mais il faut ouvrir l'app pour savoir si quelque chose bouge. Je veux être prévenu sur Discord quand un skin atteint un prix qui m'intéresse, pour vendre (ou acheter) au bon moment, à la main. Je veux aussi suivre des skins que je ne possède pas encore.

## Solution

Chaque utilisateur pose des alertes à seuil sur ses skins ou sur des skins de sa liste de suivi : « préviens-moi quand le cours passe au-dessus de X € » ou « en dessous de Y € ». Après chaque relevé, le worker vérifie les alertes et envoie un message Discord par le webhook que l'utilisateur a collé dans son profil. Une alerte ne prévient qu'une fois, puis se réarme seule quand le prix est revenu nettement de l'autre côté du seuil. Les signaux calculés (RSI, moyennes mobiles) attendent d'avoir assez d'historique pour un backtest (ADR 0003).

## User Stories

1. En tant qu'utilisateur, je veux chercher un skin dans le catalogue par son nom, afin de le suivre sans le posséder.
2. En tant qu'utilisateur, je veux une page « Suivis » qui liste les skins que je suis, avec leur valeur, leur variation sur 7 jours et un lien vers leur page.
3. En tant qu'utilisateur, je veux arrêter de suivre un skin.
4. En tant qu'utilisateur, je veux ouvrir la page d'un skin que je suis sans le posséder, avec ses courbes et ses statistiques.
5. En tant qu'utilisateur, je veux qu'un skin suivi commence à être relevé dans les minutes qui suivent, sans attendre l'heure suivante.
6. En tant qu'utilisateur, je veux poser une alerte sur un skin que je possède ou que je suis : sens (au-dessus ou en dessous), seuil en euros, et prix comparé (cours ou annonce Skinport la moins chère).
7. En tant qu'utilisateur, je veux une page « Alertes » qui liste toutes mes alertes, avec le prix actuel, l'état (en attente ou déclenchée) et la date du déclenchement.
8. En tant qu'utilisateur, je veux supprimer une alerte, ou la réarmer à la main.
9. En tant qu'utilisateur, je veux voir sur le dashboard les alertes déclenchées, pour savoir en 10 secondes quels skins demandent une décision.
10. En tant qu'utilisateur, je veux coller l'URL d'un webhook Discord dans mon profil, et recevoir aussitôt un message de test.
11. En tant qu'utilisateur, je veux renvoyer un message de test, ou retirer le webhook.
12. En tant qu'utilisateur, je veux recevoir un message Discord quand une alerte se déclenche : skin, prix actuel, seuil, prix comparé et lien vers la page du skin.
13. En tant qu'utilisateur, je ne veux pas recevoir le même message toutes les heures tant que le prix reste au-delà du seuil.
14. En tant qu'utilisateur, je veux qu'un message raté (Discord indisponible) soit renvoyé au relevé suivant, pendant 24 h.
15. En tant qu'utilisateur, je ne veux jamais voir les alertes, les suivis ni le webhook d'un autre utilisateur, et je ne veux jamais revoir mon webhook en clair une fois enregistré.
16. En tant que propriétaire, je veux un guide de déploiement sur mon serveur.

## Implementation Decisions

- Catalogue : les noms vus dans `/v1/items` de Skinport sont enregistrés comme skins à chaque relevé. Aucun appel en plus.
- Skins relevés : ceux possédés par au moins un utilisateur, suivis, ou visés par une alerte.
- Le relevé de rattrapage (toutes les 5 min) part aussi quand un suivi ou une alerte a été créé depuis le dernier relevé.
- Une alerte compare une seule série, choisie à la création : le cours (ventes Skinport, 7 j) ou l'annonce Skinport la moins chère. Jamais de repli d'une série sur l'autre.
- Une alerte ne se déclenche que sur un prix frais (moins de 3 h).
- Réarmement automatique quand le prix revient de 5 % de l'autre côté du seuil, sans message.
- Discord par webhook, un par utilisateur (ADR 0003). URL validée (`https://discord.com/api/webhooks/…` ou `discordapp.com`), jamais renvoyée par l'API ni écrite dans les logs.
- Le lien dans le message vient de la variable `APP_URL`. Sans elle, le message n'a pas de lien.
- Un message raté reste « à envoyer » et repart au relevé suivant, pendant 24 h au plus.

## Testing Decisions

- Fonction pure de décision (déclencher, réarmer, rien) testée sans base.
- Tests d'intégration de l'API (suivis, alertes, webhook, isolation entre utilisateurs) et du contrôle des alertes après un relevé, Discord simulé avec respx.

## Out of Scope

Signaux calculés et backtest (attendent l'historique, voir ADR 0003), bot Discord en message privé, alertes en pourcentage ou sur la plus-value, CSFloat comme source, comparaison « où vendre », achat ou vente automatique (jamais).
