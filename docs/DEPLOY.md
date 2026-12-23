# Déployer sur le serveur

Ton serveur a déjà un Nginx sur les ports 80 et 443, une autre app sur le port 3000 et un second site. Trois façons de déployer :

| Option | Ce qu'on touche | Risque |
|---|---|---|
| **A. Docker Compose derrière ton Nginx** (recommandée) | Un nouveau bloc Nginx pour un nouveau domaine | Aucun pour les autres sites |
| B. Dokploy sur un autre VPS | Un VPS à louer (quelques euros par mois) | Aucun |
| C. Dokploy sur ce serveur | Tous les sites passent derrière Traefik | Coupure possible de chaque site pendant la bascule |

L'option A suffit pour démarrer tout de suite. Le projet reste compatible Dokploy si tu passes à B plus tard.

## Option A : Docker Compose derrière Nginx

Remplace `skins.example.com` par ton domaine. Le DNS du domaine (enregistrement A) doit pointer vers le serveur.

### 1. Installer et récupérer le code

```bash
# Docker, s'il n'est pas déjà installé
curl -fsSL https://get.docker.com | sh

git clone https://github.com/Fvrenn/cs-bot.git
cd cs-bot
```

### 2. Créer les secrets

```bash
cp .env.example .env
chmod 600 .env
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # à lancer deux fois
nano .env
```

Dans `.env` :

```
POSTGRES_PASSWORD=<premier secret>
JWT_SECRET=<second secret>
COOKIE_SECURE=true
APP_URL=https://skins.example.com
WEB_PORT=3100
```

`.env` ne doit jamais être commité ni copié ailleurs. Si le port 3100 est pris (`ss -ltn | grep 3100`), choisis-en un autre.

### 3. Lancer

```bash
docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build
docker compose ps        # db, api, worker et web « healthy », migrate « exited (0) »
curl -I http://127.0.0.1:3100/connexion   # HTTP 200
```

`-f docker-compose.yml` est important : sans lui, Docker charge `docker-compose.override.yml`, qui ouvre la base et l'API au monde.

### 4. Brancher Nginx

Crée `/etc/nginx/sites-available/cs-bot` :

```nginx
server {
    listen 80;
    server_name skins.example.com;

    location / {
        proxy_pass http://127.0.0.1:3100;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/cs-bot /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx     # nginx -t vérifie avant de toucher aux autres sites
sudo certbot --nginx -d skins.example.com        # HTTPS
```

Ouvre `https://skins.example.com`, crée ton compte, mets ton Steam ID, puis ton webhook Discord dans le profil.

### 5. Sauvegardes

Une sauvegarde par jour, gardée 14 jours :

```bash
sudo mkdir -p /var/backups/cs-bot
sudo crontab -e
```

```cron
30 4 * * * cd /chemin/vers/cs-bot && docker compose -f docker-compose.yml exec -T db pg_dump -U cs_bot -Fc cs_bot > /var/backups/cs-bot/cs_bot-$(date +\%F).dump && find /var/backups/cs-bot -name '*.dump' -mtime +14 -delete
```

Tester une restauration au moins une fois (dans une base à part, pour ne rien écraser) :

```bash
docker compose -f docker-compose.yml exec -T db createdb -U cs_bot restore_test
docker compose -f docker-compose.yml exec -T db pg_restore -U cs_bot -d restore_test < /var/backups/cs-bot/<fichier>.dump
docker compose -f docker-compose.yml exec -T db psql -U cs_bot -d restore_test -c "select count(*) from releves"
docker compose -f docker-compose.yml exec -T db dropdb -U cs_bot restore_test
```

### Mettre à jour

```bash
cd cs-bot
docker compose -f docker-compose.yml exec -T db pg_dump -U cs_bot -Fc cs_bot > /var/backups/cs-bot/avant-maj-$(date +%F).dump
git pull
docker compose -f docker-compose.yml -f docker-compose.server.yml up -d --build
```

Les migrations passent toutes seules (service `migrate`). Pour revenir en arrière : `git checkout <commit précédent>`, puis restaurer la sauvegarde d'avant la mise à jour si le schéma a changé.

### Dépannage

```bash
docker compose -f docker-compose.yml logs -f worker    # relevés, alertes, messages Discord
docker compose -f docker-compose.yml logs -f api
docker compose -f docker-compose.yml exec api python -m cs_bot_api.cli reset-password moi@example.com
```

La page « État » du site montre aussi le dernier relevé de chaque source.

## Option B : Dokploy sur un autre VPS

1. Installer Dokploy sur le VPS neuf (voir la doc Dokploy), créer un projet, puis un service **Docker Compose** relié au dépôt GitHub, fichier `docker-compose.yml`.
2. Onglet Environment : `POSTGRES_PASSWORD`, `JWT_SECRET`, `COOKIE_SECURE=true`, `APP_URL`.
3. Ajouter le service `web` au réseau externe `dokploy-network`, puis onglet Domains : domaine sur le service `web`, port 3000, HTTPS activé.
4. Sauvegardes planifiées du volume `db-data` ou d'un `pg_dump`, vers un stockage externe.

## Points de vigilance

- **Un seul worker** à la fois, sinon les relevés et les messages Discord sont doublés. Ne lance pas le worker de ton PC sur la base du serveur.
- La base n'est jamais publiée sur Internet : seul `web` l'est, et seulement sur 127.0.0.1 dans l'option A.
- L'inscription est ouverte à quiconque connaît l'adresse du site.
