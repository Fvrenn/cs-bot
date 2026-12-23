# Alertes à seuil par webhook Discord, avant les signaux calculés

Le brief voulait des signaux calculés (RSI, moyennes mobiles, momentum) et un backtest qui prouve qu'ils font mieux que « ne rien faire » avant de brancher Discord. La collecte a démarré le 2026-12-23 sans historique : aucun backtest n'est possible avant plusieurs mois, et un RSI 14 au pas journalier demande déjà 15 jours. Le brief prévoit ce cas : de simples seuils choisis par l'utilisateur. La V2 envoie donc des alertes à seuil (« au-dessus de X € », « en dessous de Y € »), qui ne prétendent rien prédire.

Les messages partent par un webhook Discord que chaque utilisateur crée dans son propre salon et colle dans son profil.

## Considered Options

- **Signaux calculés tout de suite** : sans backtest, rien ne dit qu'ils valent mieux que le hasard, et ils affichent « Vendre » sur quelques jours de données.
- **Bot Discord en message privé** : il faut créer une application Discord, garder un jeton de bot, que chaque utilisateur partage un serveur avec le bot et donne son identifiant Discord. Un webhook se crée en 30 secondes dans les réglages d'un salon et suffit pour un usage perso ou entre amis.

## Consequences

- Les signaux calculés reviendront quand l'historique permettra un backtest, sur le cours (ADR 0001).
- L'URL d'un webhook permet d'écrire dans le salon : elle est traitée comme un secret (jamais renvoyée par l'API, jamais dans les logs).
