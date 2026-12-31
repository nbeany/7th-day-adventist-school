# Deploying to production

This is a separate path from local dev (`docker-compose.yml`). It uses
`docker-compose.prod.yml`: no bind mounts, gunicorn/nginx instead of dev
servers, and Caddy in front handling TLS automatically via Let's Encrypt.

## Prerequisites

- A server (VPS or similar) with Docker and the Docker Compose plugin installed.
- A domain name with an **A record pointing at that server's IP**. Caddy
  can't get a certificate without this resolving first.
- Ports 80 and 443 open/forwarded to the server.

## First-time setup

1. **Clone the repo onto the server** and `cd` into it.

2. **Create the production env file:**
   ```bash
   cp .env.production.example .env.production
   ```

3. **Generate a real Django secret key:**
   ```bash
   docker compose -f docker-compose.prod.yml run --rm backend \
     python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
   ```
   Paste the result into `DJANGO_SECRET_KEY` in `.env.production`.

4. **Generate a real database password:**
   ```bash
   openssl rand -base64 32
   ```
   Paste it into `POSTGRES_PASSWORD` in `.env.production`.

5. **Fill in the rest of `.env.production`:**
   - `DOMAIN` / `DJANGO_ALLOWED_HOSTS` / `CORS_ALLOWED_ORIGINS` - your real domain, consistently.
   - `CADDY_ACME_EMAIL` - a real address; Let's Encrypt uses it for renewal notices.
   - `SENTRY_DSN` - optional, leave blank to skip error tracking. Create a free project at sentry.io if you want it.
   - `AWS_STORAGE_BUCKET_NAME` and friends - optional, leave blank to keep local-disk storage (covered by the backup, but not multi-server-safe).

6. **Bring it up:**
   ```bash
   docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
   ```
   First boot: Caddy requests a certificate (takes a few seconds once DNS
   is live), the backend runs migrations automatically, and `backup` takes
   its first database snapshot immediately.

7. **Check it's actually up:**
   ```bash
   docker compose -f docker-compose.prod.yml --env-file .env.production ps
   curl -I https://your-domain.example.com
   ```
   All services should show healthy/running, and the curl should return
   `200`/`301` over HTTPS, not a certificate error.

## Going live with real data

The database starts empty - no seed data, no demo accounts. Two ways to get an admin account in:

**Fresh start (recommended):**
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec backend \
  python manage.py createsuperuser
```

**If you loaded the demo seed data to explore the app first:** wipe it before anyone real touches the system.
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec backend \
  python manage.py wipe_demo_data
```
This deletes every non-superuser account and all academic/demo data, and
asks for a typed `yes` before doing anything. It does **not** delete
superuser accounts, so create your real admin first if you want to keep
using the same account, or run `wipe_demo_data` then `createsuperuser`.

## Backups

The `backup` service saves the database and the uploaded files (logo, signature, announcement images) once a day (`BACKUP_INTERVAL_SECONDS`, default 24h) to the `db_backups` volume, keeping the last `BACKUP_RETENTION_DAYS` (default 14). Each backup is checked before it counts, and old ones are only deleted after a good new one.

**Check that backups are working.** `backup` must say `healthy`; it turns `unhealthy` when the last good backup is over an hour late:
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production ps backup
docker compose -f docker-compose.prod.yml --env-file .env.production logs --tail 20 backup
```

**Run one now:**
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec backup sh /scripts/backup.sh
```

**List backups:**
```bash
docker compose -f docker-compose.prod.yml --env-file .env.production exec backup ls -la /backups
```

**Restore one.** This replaces the live database. It saves the current state first, and if anything goes wrong the database is left as it was:
```bash
# 1. Stop the app, so nobody writes meanwhile
docker compose -f docker-compose.prod.yml --env-file .env.production stop backend reminders
# 2. Restore (type "yes" when asked)
docker compose -f docker-compose.prod.yml --env-file .env.production exec backup \
  sh /scripts/restore.sh /backups/school_db_20260101_020000.sql.gz
# 3. Start again; this also applies any newer database changes
docker compose -f docker-compose.prod.yml --env-file .env.production up -d
```
Practise this once before going live, and once a term after that.

**Keep copies somewhere else.** These backups are on the same server as the database, so they don't help if the whole server is lost. Regularly copy them off:
```bash
docker cp $(docker compose -f docker-compose.prod.yml --env-file .env.production ps -q backup):/backups ./local-backup-copy
```
then move `./local-backup-copy` to another machine or cloud storage. The files contain every student's personal data: store them encrypted or somewhere only the school's administrators can reach. If you use S3 for uploads, the uploaded files are not in these backups; turn on versioning for the bucket.

## Redeploying after a code change

```bash
git pull
docker compose -f docker-compose.prod.yml --env-file .env.production up -d --build
```
Migrations and static-file collection run automatically on backend startup.

### From GitHub, one school at a time

`.github/workflows/ci.yml` tests every push. `.github/workflows/deploy.yml` updates a school's server on demand:

1. In GitHub, open **Settings > Environments** and create an environment named after the school.
2. Add the secrets `SSH_HOST`, `SSH_USER`, `SSH_PRIVATE_KEY` and `SSH_KNOWN_HOSTS` (the output of `ssh-keyscan your-server`), and the variable `DEPLOY_PATH` (the folder the repository is cloned into on the server).
3. Run **Actions > Deploy > Run workflow** and choose the school. It runs the tests, takes a database backup, then updates the server to that exact version.

## Fee reminders

Guardians are reminded inside the portal, and by email too if `EMAIL_HOST` and the other `EMAIL_*` values are set in `.env.production`. An administrator can send reminders from the Invoices page. For a daily automatic reminder, turn it on under Settings; the `reminders` service does the rest.

## Monitoring

- **Logs:** `docker compose -f docker-compose.prod.yml --env-file .env.production logs -f backend` (or `frontend`, `caddy`, etc.)
- **Errors:** if `SENTRY_DSN` is set, unhandled backend exceptions show up in Sentry automatically.

## Troubleshooting

- **Caddy won't get a certificate:** check DNS has actually propagated (`dig +short your-domain.example.com`) and that ports 80/443 reach the server. Check `docker compose -f docker-compose.prod.yml --env-file .env.production logs caddy`.
- **500 errors with nothing in Sentry:** Sentry isn't configured, or the error happened before Django finished loading. Check `docker compose -f docker-compose.prod.yml --env-file .env.production logs backend`.
- **"relation does not exist" errors:** migrations didn't run. Run `docker compose -f docker-compose.prod.yml --env-file .env.production exec backend python manage.py migrate` manually.
