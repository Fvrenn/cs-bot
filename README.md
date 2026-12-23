# CS2 Skin Tracker

Suit la valeur d'un inventaire CS2 au cours du marché. Chacun crée un compte, renseigne son Steam ID, et voit ses skins valorisés, avec une page par skin, un dashboard et une page d'état de la collecte.

- **Cours** : médiane des ventes Skinport sur 7 jours glissants, relevée toutes les heures (voir `docs/adr/0001`).
- **Sources** : Skinport (ventes et annonces) et Market.CSGO (annonces), un appel catalogue par heure, sans clé.
- **Plus-value nette** : valeur × (1 − 2 % de frais de vente CSFloat) − prix d'achat saisi à la main.

Vocabulaire : `GLOSSARY.md`. Spec de la V1 : `.scratch/v1/spec.md`.

## Architecture

| Service | Rôle |
|---|---|
| `web` | Next.js. Seul service public. Relaie `/api/*` vers `api` (fichier `frontend/src/proxy.ts`) |
| `api` | FastAPI : comptes, inventaire, page skin, dashboard, état |
| `worker` | Relevés horaires et réimport des inventaires toutes les 6 h. **Un seul exemplaire** |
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

## Lancer avec Docker

```bash
cp .env.example .env     # renseigner POSTGRES_PASSWORD et JWT_SECRET
docker compose up --build
```

`docker-compose.override.yml` ouvre les ports en local : web sur 3000, api sur 8000, PostgreSQL sur **5433**. En production, aucun port n'est publié : le domaine se branche sur `web`.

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
