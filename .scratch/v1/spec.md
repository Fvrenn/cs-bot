Status: ready-for-agent

# V1 : voir le cours de ses skins

## Problem Statement

Je possède des skins CS2 que je revends à la main sur CSFloat. Je n'ai aucun moyen simple de voir combien vaut mon inventaire, si un skin monte ou baisse, et combien je gagnerais en le vendant, frais déduits. Les prix sont dispersés entre plusieurs places de marché qui ne veulent pas dire la même chose (annonces, ventes).

## Solution

Une application web où chacun crée un compte (email et mot de passe), renseigne son Steam ID, et voit son inventaire valorisé au cours du marché. Le cours est relevé automatiquement toutes les heures. Chaque skin a sa page avec ses courbes. Un dashboard montre la valeur totale dans le temps et les plus fortes variations. Aucun conseil d'achat ou de vente, aucune alerte en V1.

## User Stories

1. En tant que visiteur, je veux créer un compte avec un email et un mot de passe, afin d'avoir mon propre inventaire.
2. En tant qu'utilisateur, je veux me connecter et me déconnecter, afin de protéger mes données.
3. En tant qu'utilisateur, je veux que les connexions ratées répétées soient bloquées un moment, afin qu'on ne devine pas mon mot de passe.
4. En tant qu'utilisateur, je veux coller mon SteamID64 ou l'URL de mon profil Steam, afin que l'app trouve mon inventaire.
5. En tant qu'utilisateur dont l'inventaire est privé, je veux un message clair qui explique comment le rendre public.
6. En tant qu'utilisateur, je veux que mon inventaire soit importé dès que je renseigne mon Steam ID, puis réimporté à chaque connexion, toutes les 6 h et quand je clique sur « actualiser ».
7. En tant qu'utilisateur, je veux qu'un exemplaire vendu disparaisse de ma liste sans perdre le prix d'achat que j'avais saisi.
8. En tant qu'utilisateur, je veux voir mes exemplaires regroupés par skin (« ×3 »), avec la valeur unitaire, la valeur totale et la plus-value nette totale.
9. En tant qu'utilisateur, je veux déplier un skin pour saisir le prix d'achat et la date d'achat de chaque exemplaire.
10. En tant qu'utilisateur, je veux que les objets valant moins de 0,50 € ou sans prix soient exclus de la liste et de la valeur totale, et qu'ils réapparaissent seuls s'ils passent au-dessus du seuil.
11. En tant qu'utilisateur, je veux que la valeur d'un exemplaire soit le cours actuel de son skin, avec la date du dernier cours et une mention « ancienne » quand il n'y a plus de vente récente.
12. En tant qu'utilisateur, je veux voir la plus-value nette, calculée avec les frais de vente CSFloat, afin de savoir ce que je toucherais vraiment.
13. En tant qu'utilisateur, je veux une page par skin avec trois courbes légendées : cours (ventes Skinport), annonces Skinport, annonces Market.CSGO.
14. En tant qu'utilisateur, je veux choisir la période du graphique : 7 j, 30 j, 90 j, tout.
15. En tant qu'utilisateur, je veux voir un trou dans la courbe quand la collecte a été arrêtée, plutôt qu'une ligne trompeuse.
16. En tant qu'utilisateur, je veux voir un tracé estimé en pointillés entre mon achat et le premier vrai point du cours.
17. En tant qu'utilisateur, je veux voir sur la page skin la variation sur 7 et 30 jours, l'écart au pic et le nombre de ventes.
18. En tant qu'utilisateur, je veux un dashboard avec ma valeur totale dans le temps, ma plus-value nette totale et les plus fortes hausses et baisses sur 7 jours.
19. En tant qu'utilisateur, je veux une page d'état qui montre, par source, le dernier relevé réussi, le nombre de points et les erreurs.
20. En tant qu'utilisateur, je ne veux jamais voir l'inventaire ou les prix d'achat d'un autre utilisateur.
21. En tant que propriétaire de l'app, je veux réinitialiser un mot de passe par une commande côté serveur.
22. En tant que propriétaire, je veux lancer toute l'app avec `docker compose up`.

## Implementation Decisions

- Stack : `api` FastAPI, `worker` Python (APScheduler), `web` Next.js, `db` PostgreSQL (ADR 0002).
- Sources V1 : Skinport (`/v1/items` pour les annonces, `/v1/sales/history` pour les ventes) et Market.CSGO (`prices/EUR.json`, annonces). Un appel catalogue par endpoint et par heure, partagé par tous les utilisateurs. Aucune clé.
- Chaque source est un module derrière une même interface : elle renvoie des relevés (skin, type de prix, fenêtre de ventes, prix en centimes d'euro, volume).
- Cours = médiane des ventes Skinport sur 7 jours glissants (ADR 0001, amendé). Les médianes 24 h et 30 j sont stockées aussi.
- Historique stocké seulement pour les skins dont au moins un utilisateur possède un exemplaire actif.
- Phases de Doppler regroupées : annonce = la moins chère des phases, vente = médiane moyenne pondérée par le volume.
- Prix en centimes entiers, dates en UTC.
- Valeur d'un exemplaire = dernier cours. S'il n'y a jamais eu de cours, repli sur la dernière annonce Skinport, signalé comme tel.
- Plus-value nette = valeur × (1 − frais de vente CSFloat, 2 % à vérifier) − prix d'achat.
- Le tracé estimé n'entre dans aucun calcul.
- Valeur totale enregistrée par utilisateur et par jour, après chaque relevé.
- Authentification par cookie httpOnly signé (JWT). `web` relaie `/api/*` vers `api`, donc pas de CORS.

## Testing Decisions

- On teste le comportement visible : réponses HTTP de l'API, et sorties des fonctions pures de valorisation.
- Fonctions pures testées sans base : valorisation, séries avec trous, parsing des sources sur des fixtures réelles, parsing du Steam ID et de l'inventaire.
- Tests d'intégration de l'API sur un vrai PostgreSQL de test, avec les appels externes simulés.

## Out of Scope

Signaux et backtest, alertes et Discord, CSFloat comme source, comparaison « où vendre », LIS-SKINS, suivi des ventes réalisées, import des prix d'achat, float, stickers et phases Doppler distinguées, emails (vérification, mot de passe oublié), historique antérieur au démarrage de la collecte, déploiement Dokploy.

## Further Notes

À vérifier : frais exacts CSFloat, sens du `volume` Market.CSGO, limites de l'endpoint d'inventaire Steam.
