#!/bin/sh
# Puts the database - and the uploaded files saved with it - back to how
# they were in a backup made by backup.sh. Stop the app first so nothing
# writes meanwhile; DEPLOYMENT.md has the full steps:
#   ... stop backend reminders
#   ... exec backup sh /scripts/restore.sh /backups/school_db_20260901_020000.sql.gz
#   ... up -d
#
# This replaces everything currently in the database. It backs up the
# current state first, and restores in one transaction: if anything goes
# wrong, the database is left exactly as it was.
set -eu

DB_FILE="${1:-}"
if [ -z "$DB_FILE" ] || [ ! -f "$DB_FILE" ]; then
  echo "Usage: restore.sh /backups/<name>.sql.gz"
  echo "Available backups:"
  ls -la /backups/*.sql.gz 2>/dev/null || echo "  (none found in /backups)"
  exit 1
fi

# school_db_20260901_020000.sql.gz -> media_20260901_020000.tar.gz
STAMP=$(basename "$DB_FILE" .sql.gz | grep -oE '[0-9]{8}_[0-9]{6}$' || true)
MEDIA_FILE="/backups/media_${STAMP}.tar.gz"

echo "Checking the backup..."
if ! gzip -t "$DB_FILE" || ! gunzip -c "$DB_FILE" | tail -n 20 | grep -q "PostgreSQL database dump complete"; then
  echo "RESTORE STOPPED: ${DB_FILE} is incomplete or damaged. Nothing was changed." >&2
  exit 1
fi
if [ -f "$MEDIA_FILE" ] && ! tar -tzf "$MEDIA_FILE" > /dev/null; then
  echo "RESTORE STOPPED: ${MEDIA_FILE} is damaged. Nothing was changed." >&2
  exit 1
fi

echo "This will PERMANENTLY REPLACE the contents of database '${POSTGRES_NAME}' on ${POSTGRES_HOST}"
echo "with the contents of: ${DB_FILE}"
if [ -f "$MEDIA_FILE" ]; then
  echo "and put back the uploaded files from: ${MEDIA_FILE}"
fi
printf "Type 'yes' to continue: "
read -r CONFIRM
if [ "$CONFIRM" != "yes" ]; then
  echo "Aborted."
  exit 1
fi

echo "Backing up the current state first..."
sh /scripts/backup.sh

echo "Restoring..."
# lock_timeout: fail rather than wait forever if the app is still running.
if ! {
  echo "SET client_min_messages = warning;"
  echo "SET lock_timeout = '15s';"
  echo "DROP SCHEMA public CASCADE;"
  echo "CREATE SCHEMA public;"
  gunzip -c "$DB_FILE"
} | PGPASSWORD="$POSTGRES_PASSWORD" psql -q -h "$POSTGRES_HOST" -U "$POSTGRES_USER" -v ON_ERROR_STOP=1 --single-transaction -o /dev/null "$POSTGRES_NAME"; then
  echo "RESTORE FAILED: the database was left as it was. If the app is still running, stop it and try again." >&2
  exit 1
fi

# Files uploaded since the backup stay on disk; nothing refers to them.
if [ -f "$MEDIA_FILE" ] && [ -d /media ]; then
  tar -xzf "$MEDIA_FILE" -C /media
fi
echo "Restore complete."
