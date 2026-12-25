Status: ready-for-agent

# V3 : mouvements automatiques, marché et historique long

## Problem Statement

Les alertes de la V2 demandent de choisir un seuil pour chaque skin. Je ne veux pas régler quoi que ce soit : je veux que l'app repère seule les skins qui montent ou baissent nettement et me prévienne. Quand la valeur de mon inventaire bouge de 20 €, je veux savoir quels skins l'ont fait bouger. Je veux aussi voir ce qui bouge sur tout le marché, et un historique de prix sur plusieurs années, pas seulement depuis le début de la collecte.

## Solution

- **Mouvements** : pour chaque skin possédé ou suivi, l'app garde un repère (le prix au dernier message). Dès que le cours s'écarte du repère d'un palier (10 % par défaut, réglable dans le profil), elle enregistre un mouvement, prévient sur Discord et repart de ce nouveau prix. Hausse de 10 %, encore 10 %, baisse de 10 % : un message à chaque fois.
- **Dashboard** : ce qui a bougé dans l'inventaire sur 24 h, 7 j ou 30 j, avec la part de chaque skin dans la variation de la valeur totale, et les derniers mouvements.
- **Marché** : chaque jour, le cours de tous les skins du catalogue est enregistré. Une page montre les plus fortes hausses et baisses du marché et la part de skins en hausse.
- **Historique CSFloat** : la moyenne des ventes CSFloat de chaque jour, sur plusieurs années, convertie en euros, pour les skins possédés, suivis ou visés par une alerte.

## User Stories

1. En tant qu'utilisateur, je veux être prévenu sur Discord, sans rien régler, quand le cours d'un skin que je possède ou que je suis a bougé d'un palier depuis le dernier message.
2. En tant qu'utilisateur, je veux choisir la taille du palier en pourcentage dans mon profil, ou couper ces messages.
3. En tant qu'utilisateur, je veux un seul message par relevé, qui liste tous les skins qui ont bougé.
4. En tant qu'utilisateur, je ne veux pas de rafale de messages quand un prix hésite autour d'un palier.
5. En tant qu'utilisateur, je ne veux pas de message au premier relevé d'un skin, ni pour un skin qui vaut moins que le seuil d'exclusion.
6. En tant qu'utilisateur, je veux voir sur le dashboard ce qui a bougé dans mon inventaire sur 24 h, 7 j ou 30 j : variation du prix, gain ou perte par exemplaire, et part dans la variation de la valeur totale.
7. En tant qu'utilisateur, je veux voir sur le dashboard mes derniers mouvements.
8. En tant qu'utilisateur, je veux une page « Marché » avec les plus fortes hausses et baisses de tout le catalogue sur 24 h, 7 j ou 30 j, et la part de skins en hausse.
9. En tant qu'utilisateur, je veux suivre un skin depuis la page Marché, et ouvrir la page de n'importe quel skin du catalogue.
10. En tant qu'utilisateur, je veux sur la page d'un skin une courbe longue : l'historique CSFloat sur plusieurs années, et le cours journalier Skinport.
11. En tant qu'utilisateur, je veux que l'historique d'un skin que je viens de suivre arrive dans le quart d'heure.

## Implementation Decisions

- Les mouvements portent sur le cours (ventes Skinport, 7 j), la série de la valeur de l'inventaire : les chiffres du message et du dashboard concordent. Prix d'un exemplaire, pas de la position.
- Palier en points de base sur l'utilisateur (`palier_bps`, 1000 par défaut, nul = coupé), saisi en pourcentage entier de 1 à 100.
- Le palier se mesure depuis le repère, pas sur une grille fixe : un prix qui oscille autour de +10 % ne repart pas tant qu'il ne s'écarte pas encore d'un palier du dernier prix notifié.
- Premier cours d'un skin : repère posé sans message. Le repère d'un skin qui n'est plus possédé ni suivi est supprimé.
- Seulement sur un cours frais (moins de 3 h) et au-dessus du seuil d'exclusion.
- Un message Discord par utilisateur et par relevé, découpé sous la limite de 2000 caractères. Un mouvement non envoyé repart au relevé suivant pendant 24 h, comme les alertes.
- Cours journalier du marché : à chaque relevé Skinport, le cours de chaque skin du catalogue est écrit pour le jour UTC (la dernière valeur du jour gagne), dans une table distincte des relevés horaires.
- Marché : variation du cours d'aujourd'hui par rapport au dernier jour enregistré au moins 1, 7 ou 30 jours plus tôt. Skins à moins de 1 € ou à moins de 10 ventes sur 7 j écartés, pour ne pas classer du bruit.
- La page d'un skin est ouverte pour tout skin du catalogue : ses prix sont publics. Les exemplaires affichés restent ceux de l'utilisateur.
- Historique CSFloat : endpoint public non documenté `/api/v1/history/{nom}/graph` (moyenne des ventes par jour, en centimes de dollar). Conversion au taux USD→EUR de la BCE du jour (dernier taux connu les jours sans cotation), via Frankfurter. Toutes les 15 min, le worker importe les skins suivis jamais importés ou importés il y a plus de 20 h, 1,5 s entre deux appels. Une panne de CSFloat ne touche que cet historique (ADR 0004).
- C'est une moyenne : un exemplaire vendu cher pour ses stickers, son float ou sa phase la tire vers le haut. Affichée lissée par une médiane glissante sur 7 jours, comme une tendance, jamais mélangée au cours.

## Testing Decisions

- Fonction pure du palier (franchi ou non) et découpage des messages, testés sans base.
- Intégration : mouvements après un relevé (repère initial, palier franchi, oscillation, skin exclu, coupé, envoi groupé, nouvel essai), variations de l'inventaire, marché, historique CSFloat avec CSFloat et la BCE simulés par respx.

## Out of Scope

Achat ou vente automatique (jamais), signaux calculés et backtest (ADR 0003), indice de marché pondéré, mouvements sur l'annonce la moins chère.
