#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p backups
stamp="$(date +%Y%m%d-%H%M%S)"
out="backups/dialectic-${stamp}.sql.gz"
docker compose exec -T db pg_dump -U dialectic dialectic | gzip -c > "$out"
echo "Wrote $out"
