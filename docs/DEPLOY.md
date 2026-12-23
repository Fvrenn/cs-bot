# Déployer

L'app tourne sur le Dokploy du serveur (`http://147.79.21.142:3000`), comme les autres projets : un projet `cs-bot` avec trois services « Application » construits depuis GitHub, et la base `cs_bot` sur le PostgreSQL partagé `postgres-central`.

## Ce qui est en place

| Service Dokploy | Dockerfile | Commande | Rôle |
|---|---|---|---|
| `cs-bot-api` | `backend/Dockerfile` | `/bin/sh -c "alembic upgrade head && exec uvicorn …"` | API. Applique les migrations au démarrage |
| `cs-bot-worker` | `backend/Dockerfile` | `python -m cs_bot_api.worker` | Relevés, alertes Discord. **Un seul réplica** |
| `cs-bot-web` | `frontend/Dockerfile` | celle de l'image | Seul service public. Relaie `/api` vers `cs-bot-api` |

- Base : `cs_bot` (UTF-8) sur `postgres-central`, joignable en interne à `postgres-central-awgqib:5432`.
- Chaque service redéploie seul à chaque push sur `main` qui touche son dossier (`backend/**` ou `frontend/**`).
- Variables : `cs-bot-api` et `cs-bot-worker` lisent `DATABASE_URL`, `JWT_SECRET`, `COOKIE_SECURE` et `APP_URL` dans les variables du projet (`${{project.…}}`). `cs-bot-web` a `API_INTERNAL_URL=http://csbot-csbotapi-u8t596:8000`.

## Renseigner les secrets (à faire une fois)

Projet `cs-bot` → **Project Environment** :

1. `DATABASE_URL` : remplacer `MOT_DE_PASSE_POSTGRES` par le mot de passe de `postgres-central` (page du service, bouton copier). S'il contient des caractères spéciaux (`@`, `:`, `/`, `#`…), les encoder pour une URL.
2. `JWT_SECRET` : remplacer `A_GENERER` par une chaîne aléatoire d'au moins 32 caractères, par exemple le résultat de :
   ```
   python -c "import secrets; print(secrets.token_urlsafe(48))"
   ```
   L'API refuse de démarrer avec moins de 32 caractères.
3. **Update**, puis **Deploy** sur `cs-bot-api`, puis `cs-bot-worker` et `cs-bot-web`.

## Passer sur un vrai domaine en HTTPS

Le site répond pour l'instant sur une adresse `sslip.io` en HTTP, sans chiffrement : à remplacer avant d'y mettre un vrai mot de passe.

1. Chez le registrar de `timothehege.fr`, créer un enregistrement A, par exemple `skins` → `147.79.21.142`.
2. `cs-bot-web` → Domains → Add Domain : `skins.timothehege.fr`, port 3000, HTTPS activé, certificat Let's Encrypt. Supprimer le domaine `sslip.io`.
3. Project Environment : `COOKIE_SECURE=true` et `APP_URL=https://skins.timothehege.fr`, puis redéployer `cs-bot-api` et `cs-bot-worker`.

## Exploitation

- **Logs** : onglet Logs de chaque service. Le worker y écrit chaque relevé et chaque message Discord raté.
- **Mot de passe oublié** : `cs-bot-api` → Open Terminal → `python -m cs_bot_api.cli reset-password moi@example.com`.
- **Sauvegardes** : `postgres-central` → Backups (la base `cs_bot` y est maintenant, avec les autres).
- Ne jamais passer `cs-bot-worker` à plus d'un réplica : les relevés et les messages Discord seraient doublés.

## Sans Dokploy

`docker compose up` lance tout, base comprise (`docker-compose.yml`). Derrière un Nginx existant, `docker-compose.server.yml` publie le site sur `127.0.0.1:${WEB_PORT}` seulement :

```bash
cp .env.example .env    # POSTGRES_PASSWORD, JWT_SECRET, COOKIE_SECURE, APP_URL
docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build
```

Puis un bloc Nginx `proxy_pass http://127.0.0.1:3100;` et `certbot --nginx -d <domaine>`.
