#!/usr/bin/env bash
# Nocna kopia bazy ZeroRisk (pg_dump) – uruchamiana z crona na VPS, docs/docker.md.
#
# Zapisuje spakowany zrzut do $BACKUP_DIR/zerorisk-RRRR-MM-DD_GGMMSS.dump i zostawia
# $KEEP najnowszych. Stare kopie są usuwane dopiero po udanym zrzucie, więc awaria
# nie zostawi serwera bez żadnej kopii. Katalog z kopiami leży poza repozytorium.
set -euo pipefail

PROJECT_DIR="${PROJECT_DIR:-/srv/projekt/zerorisk}"
BACKUP_DIR="${BACKUP_DIR:-/srv/projekt/backups}"
KEEP="${KEEP:-7}"

log() { printf '%s %s\n' "$(date '+%F %T')" "$*"; }

umask 027
mkdir -p "$BACKUP_DIR"
cd "$PROJECT_DIR"

target="$BACKUP_DIR/zerorisk-$(date +%F_%H%M%S).dump"
partial="$target.partial"
trap 'rm -f "$partial"' EXIT

# Login i nazwa bazy pochodzą ze zmiennych kontenera db (.env), nie z hosta.
docker compose exec -T db sh -c \
  'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' > "$partial"

# Zrzut musi być czytelny dla pg_restore, inaczej nie liczy się jako kopia.
docker compose exec -T db pg_restore --list < "$partial" > /dev/null

mv "$partial" "$target"
log "OK: $target ($(du -h "$target" | cut -f1))"

# Nazwy zawierają datę, więc sortowanie alfabetyczne = chronologiczne.
find "$BACKUP_DIR" -maxdepth 1 -name 'zerorisk-*.dump' -print \
  | sort -r | tail -n +"$((KEEP + 1))" \
  | while read -r old; do rm -f -- "$old"; log "Usunięto starą kopię: $old"; done
