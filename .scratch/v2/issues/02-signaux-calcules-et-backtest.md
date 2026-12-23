Status: needs-info

# Signaux calculés et backtest

ADR 0003 : les alertes à seuil remplacent les signaux tant qu'il n'y a pas d'historique. À reprendre quand le cours aura au moins 90 jours de relevés (vers fin mars 2027).

- Backtest sur le cours : signaux (RSI, moyennes mobiles, écart au pic) contre « ne rien faire » et des dates au hasard, frais CSFloat compris.
- S'ils ne font pas mieux, le dire et garder les seuils.
- Horizons séparés : court terme (7 j) et tendance (30 à 90 j). « Données insuffisantes » sous 15 points au pas choisi.
