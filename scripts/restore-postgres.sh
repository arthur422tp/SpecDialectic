#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
yes=false
file=""
for arg in "$@"; do
  case "$arg" in
    --yes) yes=true ;;
    *) file="$arg" ;;
  esac
done
if [[ -z "$file" || ! -f "$file" ]]; then
  echo "Usage: $0 --yes <backup.sql.gz>" >&2
  exit 2
fi
if [[ "$yes" != true ]]; then
  echo "Refusing to restore without --yes (destructive)." >&2
  exit 2
fi
gzip -dc "$file" | docker compose exec -T db psql -U dialectic -d dialectic -v ON_ERROR_STOP=1
echo "Restored $file"
