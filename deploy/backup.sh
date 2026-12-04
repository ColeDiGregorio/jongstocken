#!/usr/bin/env bash
# Nightly database backup (context/DEPLOY.md, "Backups").
#
# Dumps the jongstocken database from the db container into BACKUP_DIR, keeps the last
# BACKUP_KEEP_DAYS days, and, if BACKUP_RCLONE_REMOTE is set and rclone is installed,
# copies the folder off the machine. Picks, rollovers and participants can't be rebuilt
# from prices, so these dumps are the only copy of them.
#
# Run from anywhere: deploy/backup.sh   (reads settings from the repo's .env)
# Restore:           see context/DEPLOY.md

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO"

env_value() {  # the value of $1 in .env, without exporting the whole file
  { grep -E "^$1=" .env 2>/dev/null || true; } | tail -n 1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//'
}

POSTGRES_USER="$(env_value POSTGRES_USER)"
POSTGRES_DB="$(env_value POSTGRES_DB)"
BACKUP_DIR="${BACKUP_DIR:-$(env_value BACKUP_DIR)}"
BACKUP_DIR="${BACKUP_DIR:-$HOME/jongstocken-backups}"
BACKUP_KEEP_DAYS="${BACKUP_KEEP_DAYS:-$(env_value BACKUP_KEEP_DAYS)}"
BACKUP_KEEP_DAYS="${BACKUP_KEEP_DAYS:-14}"
BACKUP_RCLONE_REMOTE="${BACKUP_RCLONE_REMOTE:-$(env_value BACKUP_RCLONE_REMOTE)}"

: "${POSTGRES_USER:?POSTGRES_USER missing from .env}"
: "${POSTGRES_DB:?POSTGRES_DB missing from .env}"

mkdir -p "$BACKUP_DIR"
chmod 700 "$BACKUP_DIR"
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
out="$BACKUP_DIR/jongstocken-$stamp.dump"

# Custom format (-Fc): compressed, and pg_restore can restore one table if needed.
docker compose exec -T db pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc > "$out.partial"
if [ ! -s "$out.partial" ]; then
  echo "backup failed: empty dump" >&2
  rm -f "$out.partial"
  exit 1
fi
mv "$out.partial" "$out"
chmod 600 "$out"
echo "wrote $out ($(du -h "$out" | cut -f1))"

find "$BACKUP_DIR" -name 'jongstocken-*.dump' -type f -mtime "+$BACKUP_KEEP_DAYS" -print -delete

if [ -n "$BACKUP_RCLONE_REMOTE" ]; then
  if command -v rclone >/dev/null; then
    rclone copy "$BACKUP_DIR" "$BACKUP_RCLONE_REMOTE" --include 'jongstocken-*.dump'
    echo "copied to $BACKUP_RCLONE_REMOTE"
  else
    echo "BACKUP_RCLONE_REMOTE is set but rclone isn't installed; dump kept locally only" >&2
    exit 2
  fi
fi
