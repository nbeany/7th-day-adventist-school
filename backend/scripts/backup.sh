#!/bin/sh
# Backs up the database and the uploaded files (logo, signature,
# announcement images), then deletes backups older than
# BACKUP_RETENTION_DAYS. Runs daily in the `backup` service, or by hand:
#   docker compose -f docker-compose.prod.yml --env-file .env.production \
#     exec backup sh /scripts/backup.sh
#
# Exits non-zero, and deletes nothing, unless the new backup is complete.
set -eu

TIMESTAMP=$(date +%Y%m%d_%H%M%S)
DB_FILE="/backups/${POSTGRES_NAME}_${TIMESTAMP}.sql.gz"
MEDIA_FILE="/backups/media_${TIMESTAMP}.tar.gz"

# Backups get their real name only once they are complete, so an interrupted
# one can't be mistaken for a good one. The next run overwrites these.
DB_PARTIAL="/backups/in-progress.database"
MEDIA_PARTIAL="/backups/in-progress.media"

echo "Backing up ${POSTGRES_NAME}@${POSTGRES_HOST} -> ${DB_FILE}"
PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -h "$POSTGRES_HOST" -U "$POSTGRES_USER" -Z 6 -f "$DB_PARTIAL" "$POSTGRES_NAME"
if ! gunzip -c "$DB_PARTIAL" | tail -n 20 | grep -q "PostgreSQL database dump complete"; then
  echo "BACKUP FAILED: the database dump is incomplete." >&2
  exit 1
fi

if [ -d /media ]; then
  tar -czf "$MEDIA_PARTIAL" -C /media .
  mv "$MEDIA_PARTIAL" "$MEDIA_FILE"
fi
mv "$DB_PARTIAL" "$DB_FILE"

# Watched by the service's healthcheck.
touch /backups/.last_success
echo "Backup complete: ${DB_FILE} ($(du -h "$DB_FILE" | cut -f1))"

RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
find /backups -name "${POSTGRES_NAME}_*.sql.gz" -mtime "+${RETENTION_DAYS}" -delete
find /backups -name "media_*.tar.gz" -mtime "+${RETENTION_DAYS}" -delete
echo "Pruned backups older than ${RETENTION_DAYS} days."
