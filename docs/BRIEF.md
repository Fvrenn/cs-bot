# Brief : CS2 Skin Tracker

Ce document est le point de départ pour Claude Code. Il contient ce qui est décidé, ce qui a été appris en production, et ce qui reste à trancher avec moi.

## 0. Comment travailler avec ce brief

- Réponds-moi en français, simplement. Je ne suis pas expert en infra ni en trading.
- **Lis d'abord le repo** (`CLAUDE.md`, `docs/`, `backend/`, `frontend/`) avant de me poser des questions. Ne me demande jamais ce que le code peut t'apprendre.
- L'app existe déjà et a tourné en production. **Par défaut on la fait évoluer, on ne repart pas de zéro.** Si une partie mérite d'être réécrite, justifie-le et demande-moi.
- Les faits marqués **[à vérifier]** viennent de tests anciens ou de projets tiers. Vérifie-les par un vrai appel ou dans la doc officielle avant de coder dessus.
- Pendant l'interview, pose les questions une par une, avec ta recommandation à chaque fois.
- Utilise les skills quand elles s'appliquent : `research` pour les API, `diagnosing-bugs` pour les bugs, `tdd` pour la logique de prix et de signaux, `codebase-design` pour les interfaces entre modules, `domain-modeling` pour le vocabulaire, `code-review` avant de clore un ticket.
- Découpe en tranches verticales : chaque ticket livre quelque chose de visible et testable, pas une couche technique isolée.

## 1. Le but

Une application web qui suit la valeur de mon inventaire CS2 et m'aide à décider **quand vendre et quand acheter**, puis me prévient sur Discord au bon moment.

Utilisateurs : moi et quelques amis. Chacun a son compte et ne voit que son inventaire.

L'app est réussie si, en l'ouvrant, je sais en 10 secondes :

1. combien vaut mon inventaire et comment il évolue ;
2. quels skins demandent une décision aujourd'hui, et pourquoi ;
3. où vendre pour toucher le plus, frais déduits.

## 2. L'existant

| Partie | Techno |
|---|---|
| Backend | Python 3.12+, FastAPI, SQLAlchemy 2 async, asyncpg, Alembic, APScheduler, JWT + bcrypt |
| Frontend | Next.js 14 App Router, TypeScript strict, Tailwind, Recharts, TanStack Query, Zustand |
| Base | PostgreSQL 16 : `users`, `skins`, `price_history`, `watchlist`, `alert_logs` |

Déjà fait : comptes, import de l'inventaire Steam, page « Mes skins », page détail avec graphique et plus-value, analyse technique (RSI, moyennes mobiles, momentum, écart au pic), relevé automatique des prix, environ 295 000 points d'historique Steam.

**Les données de production sont à conserver.** Aucune migration destructive sans sauvegarde testée.

Conventions à garder : prix en centimes entiers, dates en UTC (`TIMESTAMPTZ`), aucun `any` en TypeScript.

## 3. Bugs et défauts connus

### 3.1 Les graphiques courts sont vides (priorité 1)

`GET /skins/{id}?days=7` ne renvoie aucun prix récent, alors que la base contenait 827 points CSFloat et 555 points Skinport sur 7 jours pour le même skin. La vue 365 jours perd elle aussi les jours où CSFloat est présent.

Cause très probable, à confirmer par un test qui échoue d'abord :

- dans `routers/skins.py`, CSFloat est classé avant Skinport ;
- CSFloat ne remplit que `price_min`, et `price_median` reste `NULL` ;
- la requête calcule la moyenne de `price_median`, choisit la ligne CSFloat (nulle), puis l'élimine.

Le filtre sur l'enum `source` est une fausse piste déjà explorée. Retire les contournements ajoutés à cause d'elle (filtre `.in_()` puis repli sur Steam) s'ils ne servent plus.

### 3.2 Les prix CSFloat sont en dollars mais affichés en euros

Convertis avec un taux quotidien (BCE par exemple). Garde le montant et la devise d'origine, et prévois la correction des anciennes lignes.

### 3.3 On mélange des prix qui ne veulent pas dire la même chose

- Une **annonce** (prix demandé) n'est pas une **vente** (prix payé).
- Le prix Steam est souvent plus haut que celui des autres places.

Passer de Steam à Skinport sur une même courbe crée une fausse chute, donc un faux signal « Vendre ». **Règle : une courbe et un signal utilisent une seule source et un seul type de prix.** Plusieurs sources s'affichent en plusieurs courbes légendées.

### 3.4 Les relevés dépassent les limites des API

- CSFloat : 1 600 points en 8 h, soit pile 200 par heure, ce qui correspond au plafond supposé.
- Skinport : les relevés alternaient entre environ 10 points une heure et 2 la suivante, ce qui ressemble à un blocage d'une heure.

### 3.5 Le pic de prix n'est pas rempli

`peak_price` reste vide sur la page détail.

## 4. Sources de prix

Commence par un ticket `research` : appelle chaque API pour de vrai, enregistre un exemple de réponse comme fixture de test, note la devise, le type de prix, les limites et les conditions d'utilisation. N'intègre rien qui n'a pas passé cette étape.

| Source | Usage prévu | Accès | Limites |
|---|---|---|---|
| **Skinport** `/v1/items` | Annonces en EUR, tout le catalogue en un appel | Sans clé, en-tête `Accept-Encoding: br` | 8 requêtes / 5 min, cache 5 min. Blocage possible vers 24 requêtes / h **[à vérifier]** |
| **Skinport** `/v1/sales/history` | Ventes sur 24 h, 7 j, 30 j, 90 j | Sans clé | Même ordre de grandeur **[à vérifier]** |
| **Market.CSGO** `https://market.csgo.com/api/v2/prices/EUR.json` | Annonces, tout le catalogue | Sans clé | 2 requêtes / s max, ban signalé à partir de 5 **[à vérifier]** |
| **Market.CSGO** `full-history/{id}.json` | **Vraies ventes**, jusqu'à 6 000 par fichier | Sans clé, chemin exact **[à vérifier]** | Mis à jour environ toutes les heures |
| **LIS-SKINS** `https://lis-skins.com/market_export_json/csgo.json` | Annonces, tout le catalogue, sans doute en USD **[à vérifier]** | Sans clé | Lire `unlocked_price`, pas `price` |
| **CSFloat** `/api/v1/listings` | Annonce la moins chère, en centimes USD | Clé API | 200 requêtes / h par clé **[à vérifier]**. Lire les en-têtes `x-ratelimit-*` |
| **Steam** `/market/pricehistory/` | Historique long terme | Cookie de session qui expire | Source facultative : l'app doit marcher sans |
| **White.market** `https://export.white.market/v1/prices/730.json` | Annonces en USD | Sans clé | Plus tard |
| **OpenSkin** `https://openskin.dev` | Buff163 et YouPin comme référence | Annoncé sans clé | Quotas et conditions inconnus. Plus tard, et jamais indispensable |

Règles de collecte :

- **Un appel « catalogue » par source, partagé par tous les skins et tous les utilisateurs.** Jamais un appel par skin quand un export complet existe.
- Skinport : un appel toutes les 10 à 15 min au total.
- CSFloat : seulement les skins à plus de 10 €, avec un budget global de 160 requêtes / h, et les plus chers en premier si le budget ne suffit pas.
- Respecter `Retry-After`. Ne pas contourner les limites avec plusieurs clés ou des proxys.
- Une source en panne ne bloque pas les autres. L'interface affiche la date du dernier prix et signale une donnée trop ancienne.
- Chaque source est un module derrière une même interface, pour en ajouter une sans toucher au reste.
- Prévoir une réduction des vieux relevés (par exemple un point par heure après 30 jours).

## 5. Fonctionnalités

### V1

1. **Correction des défauts de la section 3.**
2. **Collecte fiable** : Skinport, Market.CSGO, LIS-SKINS, CSFloat.
3. **Page skin** : courbes par source, annonces et ventes distinguées, prix d'achat, plus-value **nette de frais**, comparaison « où vendre ».
4. **Signaux** (section 6).
5. **Dashboard** : valeur totale dans le temps, plus fortes hausses et baisses, liste « à décider aujourd'hui ».
6. **Page d'état** : dernier relevé réussi, nombre de points et erreurs par source.

### V2

7. **Alertes Discord en message privé**, avec les états `passive → active → alert → reminder → sold`, sans répétition inutile. Chaque alerte donne le prix, la raison et un lien.
8. **Market et watchlist** : suivre des skins que je ne possède pas, avec un prix cible.

### Hors périmètre

Achat ou vente automatique, stockage d'identifiants Steam, application mobile native.

## 6. Signaux d'achat et de vente

- Calcul **côté serveur**, dans un module pur et testé. La page et Discord utilisent le même résultat.
- Deux horizons affichés séparément : **court terme (7 jours)**, car les skins bougent vite, et **tendance (30 à 90 jours)**. Changer la période du graphique ne change pas le signal.
- Séries à pas régulier. Un RSI 14 demande au moins 15 points au pas choisi : sinon afficher « données insuffisantes », jamais un conseil.
- Le volume de ventes compte : un mouvement sur 2 ventes n'est pas une tendance.
- Chaque signal s'explique en une phrase simple, avec les chiffres utilisés.
- **Avant de brancher Discord, faire un backtest** sur l'historique Steam existant : comparer les signaux à « ne rien faire » et à des dates au hasard, frais compris. Si les signaux ne font pas mieux, me le dire et proposer autre chose, comme de simples seuils choisis par l'utilisateur.
- Présenter les signaux comme une aide, pas comme une garantie.

## 7. Qualité et sécurité

- Tests sur les conversions, les agrégations, les signaux et les clients API (avec fixtures, sans réseau). Un test de bout en bout : connexion, inventaire, page skin.
- Types frontend générés depuis l'OpenAPI de FastAPI, pour éviter les écarts entre les deux.
- CI GitHub Actions : lint, types, tests, build.
- Aucun secret dans le code, les logs, les tickets ou l'historique Git. Vérifier l'historique et fournir un `.env.example` sans valeurs.
- Des secrets ont été exposés par le passé : lister ceux à renouveler (JWT, clé CSFloat, session Steam, jeton GitHub, mots de passe) et me guider. Ne jamais les afficher.
- Remplacer le mot de passe Postgres par défaut. Base jamais accessible depuis Internet.
- Limiter les tentatives de connexion. Vérifier par un test qu'un utilisateur ne peut pas lire les skins d'un autre.

## 8. Déploiement : Dokploy, plus tard

Je déploierai avec **Dokploy**. Ne déploie rien maintenant, mais rends le projet compatible dès la V1.

**À préparer pendant la V1**

- Un `Dockerfile` pour le backend et un pour le frontend (build multi-étapes, utilisateur non root, sortie `standalone` pour Next.js).
- Un `docker-compose.yml` avec `web`, `api`, `worker`, `db` et une étape de migration Alembic qui s'exécute avant `api` et `worker`.
- `worker` tourne en **un seul exemplaire**, dans son propre conteneur, sinon les relevés sont doublés.
- `web` est le seul service public. Next.js relaie `/api` vers `http://api:8000` : pas de CORS, et pas d'URL publique figée au build.
- `expose` et non `ports` en production. Un `docker-compose.override.yml` ouvre les ports en local.
- Healthchecks sur tous les services, logs sur la sortie standard, arrêt propre du worker.
- Toute la configuration par variables `${NOM}`, renseignées dans Dokploy.
- Volume **nommé** pour Postgres : les sauvegardes de volumes Dokploy ne couvrent pas les bind mounts.
- `docker compose up` doit suffire à lancer toute l'app sur ma machine.

**À faire le jour du déploiement**

- `web` rejoint le réseau externe `dokploy-network`. Le domaine et le HTTPS se règlent dans l'onglet Domains.
- **Attention au serveur actuel** : Nginx y occupe les ports 80 et 443, et une autre app le port 3000. Dokploy a besoin des trois (Traefik et son interface). Un second site et une autre app en dépendent aussi. Me proposer au moins deux options avant toute action : un VPS séparé pour Dokploy, ou la migration de tous les sites derrière Traefik, avec le risque de coupure de chacune.
- Écrire `docs/DEPLOY-DOKPLOY.md` : création du projet, variables, domaine, sauvegardes planifiées, retour arrière.
- Plan de migration des données : `pg_dump` de la base actuelle, restauration, comparaison du nombre de lignes, puis bascule. Arrêter l'ancien scheduler **avant** de démarrer le nouveau.

## 9. À trancher avec moi pendant l'interview

1. Seuils d'alerte : quelle baisse depuis le pic, quel gain, réglables par skin ou globaux ?
2. Où est-ce que je vends en réalité, donc quels frais et quelle source servent de référence ?
3. Mes prix d'achat : saisie à la main, import, ou les deux ?
4. Inscription ouverte ou sur invitation ?
5. Discord : un bot en message privé ou un simple webhook pour commencer ?
6. Skins en double : regroupés ou affichés un par un ?
7. Objets sans valeur (graffitis, médailles, pièces) : ignorés totalement ou relevés rarement ?

## 10. Terminé quand

- Les vues 7 j et 30 j affichent les prix récents pour tous les skins relevés.
- 48 h de collecte sans blocage par une source, visible dans la page d'état.
- Aucun montant en dollars affiché comme des euros.
- Aucun signal calculé sur un mélange de sources ou sur trop peu de points.
- `docker compose up` lance tout sur une machine neuve, tests et CI au vert.
