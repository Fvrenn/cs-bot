# Historique long par l'endpoint public de CSFloat

La collecte a démarré le 2026-12-23 : sans historique, impossible de dire si un skin est cher ou bon marché par rapport à son passé, ni de préparer un backtest. Aucune source ne donne l'historique du cours Skinport : l'API Skinport ne publie que des agrégats (24 h, 7 j, 30 j, 90 j), et l'historique du marché Steam demande d'être connecté au compte Steam de l'utilisateur, ce qu'on refuse. CSFloat publie sans clé la moyenne des ventes de chaque jour depuis 2020 (`/api/v1/history/{nom}/graph`). On l'importe pour les skins suivis, converti en euros au taux BCE du jour.

## Considered Options

- **Attendre nos propres relevés** : fiable, mais des mois sans historique.
- **Historique Steam** : demanderait le cookie de session Steam de l'utilisateur.
- **API payantes (Pricempire, SteamApis)** : abonnement et clé à garder, pour un usage perso.

## Consequences

- C'est une moyenne, pas une médiane : un exemplaire vendu cher pour ses stickers, son float ou sa phase la tire vers le haut. Sur la Redline FT, elle vaut le double du cours Skinport ; sur une caisse, la courbe est régulière. On l'affiche lissée par une médiane glissante sur 7 jours, comme une tendance, séparée du cours, qui garde sa source (ADR 0001).
- Aucun critère automatique ne distingue une courbe fiable d'une courbe tirée par les variantes : comparer son niveau au cours échoue sur les objets à quelques centimes, moins chers sur CSFloat que sur Skinport.
- L'endpoint n'est pas documenté : CSFloat peut le couper ou le changer. Une panne ne touche que l'historique ; ce qui est déjà importé reste en base.
- Le dollar est converti au taux du jour de la vente, pas au taux d'aujourd'hui : la courbe ne bouge pas avec le change actuel.
