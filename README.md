# CS2 Skin Tracker

Suit la valeur d'un inventaire CS2 au cours du marché. Chacun crée un compte, renseigne son Steam ID, et voit ses skins valorisés, avec une page par skin, un dashboard et une page d'état de la collecte. On peut aussi suivre des skins qu'on ne possède pas, être prévenu sur Discord quand un skin bouge, et voir ce qui bouge sur tout le marché.

- **Cours** : médiane des ventes Skinport sur 7 jours glissants, relevée toutes les heures (voir `docs/adr/0001`).
- **Sources** : Skinport (ventes et annonces) et Market.CSGO (annonces), un appel catalogue par heure, sans clé.
- **Plus-value nette** : valeur × (1 − 2 % de frais de vente CSFloat) − prix d'achat saisi à la main.
- **Alertes** : « préviens-moi quand le cours passe au-dessus (ou en dessous) de X € ». Contrôlées après chaque relevé, un message Discord par déclenchement (`docs/adr/0003`).
- **Mouvements** : sans rien régler, un message Discord groupé dès que le cours d'un skin possédé ou suivi s'écarte d'un palier (10 % par défaut) depuis le dernier message.
- **Marché** : le cours de tout le catalogue est gardé une fois par jour ; la page Marché classe les plus fortes hausses et baisses sur 24 h, 7 j et 30 j.
- **Historique long** : moyenne des ventes CSFloat par jour depuis 2020, en euros au taux BCE du jour, lissée sur 7 jours (`docs/adr/0004`).

Vocabulaire : `GLOSSARY.md`. Specs : `.scratch/v1/spec.md`, `.scratch/v2/spec.md`, `.scratch/v3/spec.md`. Déploiement : `docs/DEPLOY.md`.

## Architecture

| Service | Rôle |
|---|---|
| `web` | Next.js. Seul service public. Relaie `/api/*` vers `api` (fichier `frontend/src/proxy.ts`) |
| `api` | FastAPI : comptes, inventaire, page skin, dashboard, état |
| `worker` | Relevés horaires (et de rattrapage), alertes et mouvements Discord, historique CSFloat, réimport des inventaires toutes les 6 h. **Un seul exemplaire** |
| `db` | PostgreSQL |

## Lancer en local sans Docker

Prérequis : PostgreSQL sur `localhost:5432` (DBngin par exemple), `uv`, Node 24.

```bash
# Base en UTF-8 obligatoire (les couteaux ont un « ★ » dans leur nom)
psql -U postgres -c "create database cs_bot encoding 'UTF8' lc_collate 'C' lc_ctype 'C' template template0"

cd backend
cp .env.example .env          # puis renseigner JWT_SECRET
uv sync
uv run alembic upgrade head
uv run uvicorn cs_bot_api.main:app --port 8000     # terminal 1
uv run python -m cs_bot_api.worker                 # terminal 2

cd ../frontend
npm install
npm run dev                                        # terminal 3 → http://localhost:3000
```

Sous Windows (PowerShell), une fois les dépendances installées, un terminal par service :

```powershell
cd C:\chemin\vers\cs-bot\backend; uv run uvicorn cs_bot_api.main:app --port 8000
cd C:\chemin\vers\cs-bot\backend; uv run python -m cs_bot_api.worker
cd C:\chemin\vers\cs-bot\frontend; npm run dev
```

PowerShell 5 ne connaît pas `&&` : sépare les commandes par `;` ou par des lignes.

## Lancer avec Docker

```bash
cp .env.example .env     # renseigner POSTGRES_PASSWORD et JWT_SECRET
docker compose up --build
```

`docker-compose.override.yml` ouvre les ports en local : web sur 3000, api sur 8000, PostgreSQL sur **5433**. En production, aucun port n'est publié : le domaine se branche sur `web`.

Sur un serveur, suivre `docs/DEPLOY.md`.

### Collecter dès maintenant sur le serveur

L'historique commence au premier relevé, et chaque heure d'arrêt laisse un trou. Pour collecter avant le déploiement complet, lance seulement la base et le worker sur le serveur. Ils n'ouvrent aucun port :

```bash
docker compose -f docker-compose.yml up -d db migrate worker
```

Le worker ne relève que les skins possédés par au moins un compte. Il faut donc aussi lancer `api` et `web`, au moins le temps de créer ton compte et de saisir ton Steam ID.

## Tests et vérifications

```bash
cd backend
uv run pytest            # base de test : cs_bot_test sur localhost (variable DATABASE_URL)
uv run ruff check . && uv run mypy src tests

cd ../frontend
npm run lint && npm run typecheck && npm run build
```

Après un changement de l'API, régénère les types du frontend :

```bash
cd backend && uv run python -m cs_bot_api.export_openapi ../frontend/openapi.json
cd ../frontend && npm run gen:api
```

## Administration

```bash
cd backend && uv run python -m cs_bot_api.cli reset-password moi@example.com
# avec Docker :
docker compose exec api python -m cs_bot_api.cli reset-password moi@example.com
```
