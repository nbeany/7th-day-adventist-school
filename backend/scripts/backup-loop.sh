#!/bin/sh
# Entrypoint for the `backup` service: backs up right away (so a fresh
# deploy has one), then every BACKUP_INTERVAL_SECONDS (default: a day).
# After a failure it tries again in 10 minutes, and the service shows as
# "unhealthy" in `docker compose ps` until a backup succeeds.
set -u

while true; do
  if sh /scripts/backup.sh; then
    sleep "${BACKUP_INTERVAL_SECONDS:-86400}"
  else
    echo "BACKUP FAILED at $(date). Trying again in 10 minutes." >&2
    sleep 600
  fi
done
