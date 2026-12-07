#!/usr/bin/env bash
set -euo pipefail
umask 077
: "${DESK_STATE_ROOT:?provide the reviewed state root}"
case "$DESK_STATE_ROOT" in /srv/sugan-desk/*) ;; *) printf '%s\n' 'Unreviewed state path.' >&2; exit 2;; esac
test "$(realpath -m -- "$DESK_STATE_ROOT")" = "$DESK_STATE_ROOT"
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
id="$(docker compose -p sugan-desk -f "$root/ops/compose.yaml" ps -q postgres)"
test -n "$id"
test "$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project"}}' "$id")" = sugan-desk
directory="$DESK_STATE_ROOT/backups"
mkdir -p -- "$directory"
file="$directory/sugan-desk-$(date -u +%Y%m%dT%H%M%SZ).dump"
docker exec "$id" pg_dump -U sugan_admin -d sugan_desk --format=custom > "$file.pending"
test -s "$file.pending"
docker exec -i "$id" pg_restore --list < "$file.pending" > /dev/null
mv -- "$file.pending" "$file"
printf '%s\n' 'Scoped database backup created and its archive index checked. A restore drill is still required.'
