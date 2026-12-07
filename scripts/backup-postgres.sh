#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p backups
stamp="$(date +%Y%m%d-%H%M%S)"
out="backups/dialectic-${stamp}.sql.gz"
tmp="$(mktemp "backups/.dialectic-${stamp}.sql.gz.XXXXXX")"
cleanup() { rm -f "$tmp"; }
trap cleanup EXIT
docker compose exec -T db pg_dump --clean --if-exists -U dialectic dialectic | gzip -c > "$tmp"
mv "$tmp" "$out"
trap - EXIT
echo "Wrote $out"
