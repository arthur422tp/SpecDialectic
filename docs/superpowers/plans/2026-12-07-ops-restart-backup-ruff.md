# Ops Restart, Backup, and Ruff Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add Compose restart policies, Postgres backup/restore scripts with docs, and CI ruff — a small ops batch before LangGraph interrupt work.

**Architecture:** Keep changes mechanical and reversible. `migrate` stays a one-shot job without restart. Backups go to gitignored `backups/` via `docker compose exec`. Ruff is a dev dependency; CI fails on lint before unittest when practical.

**Tech Stack:** Docker Compose, `pg_dump`/`psql` inside the `postgres:16` service, uv, ruff, GitHub Actions.

## Global Constraints

- Spec: `docs/superpowers/specs/2026-12-07-ops-restart-backup-ruff-design.md`
- **No** mypy, Docker build CI job, pip-audit, Dependabot, image digest pins, interrupt
- `migrate` service must **not** get `restart:`
- Prefer fixing ruff findings with minimal diffs; if too many, narrow `[tool.ruff]` / per-file ignores rather than large rewrites
- Tests: unittest suite must stay green; optional small tests for compose config / script presence
- Branch: `feat/ops-restart-backup-ruff` from current `main`
- Commit per task; push/PR when the human asks

## File map

| File | Responsibility |
|---|---|
| `compose.yaml` | `restart` on `db` / `app` |
| `compose.pilot.yaml` | `restart` on `pilot` |
| `scripts/backup-postgres.sh` | create timestamped `.sql.gz` |
| `scripts/restore-postgres.sh` | restore with `--yes` gate |
| `.gitignore` | ignore `backups/` |
| `docs/DEVELOPMENT.md` | backup/restore drill + Postgres test note |
| `pyproject.toml` / `uv.lock` | ruff dev dependency + tool config |
| `.github/workflows/ci.yml` | `ruff check` step |
| `tests/test_ops_scripts.py` | scripts exist, executable bits, compose mentions restart |

---

### Task 1: Compose restart policies

**Files:**
- Modify: `compose.yaml`
- Modify: `compose.pilot.yaml`
- Create: `tests/test_ops_scripts.py` (compose assertions)

**Interfaces:**
- Produces: `db`/`app`/`pilot` have `restart: unless-stopped`; `migrate` has no `restart` key

- [ ] **Step 1: Write failing test**

```python
# tests/test_ops_scripts.py
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class OpsScriptsTests(unittest.TestCase):
    def test_compose_platform_restart_policies(self):
        text = (ROOT / "compose.yaml").read_text()
        self.assertIn("restart: unless-stopped", text)
        self.assertRegex(text, r"db:\n(?:.*\n)*?    restart: unless-stopped")
        self.assertRegex(text, r"app:\n(?:.*\n)*?    restart: unless-stopped")
        migrate = text.split("migrate:", 1)[1].split("app:", 1)[0]
        self.assertNotIn("restart:", migrate)

    def test_compose_pilot_restart_policy(self):
        text = (ROOT / "compose.pilot.yaml").read_text()
        self.assertIn("restart: unless-stopped", text)


if __name__ == "__main__":
    unittest.main()
```

(If regex is brittle, assert by parsing with a simple line scan: after `db:` until next top-level key, require restart; same for `app`; migrate block must lack restart.)

- [ ] **Step 2: Run RED**

`uv run python -m unittest tests.test_ops_scripts -v`  
Expected: FAIL (no restart yet)

- [ ] **Step 3: Edit compose files**

`compose.yaml`:

```yaml
  db:
    image: postgres:16
    restart: unless-stopped
    ...
  app:
    build: .
    restart: unless-stopped
    ...
  # migrate: do not add restart
```

`compose.pilot.yaml`:

```yaml
  pilot:
    build: .
    restart: unless-stopped
    ...
```

- [ ] **Step 4: GREEN + commit**

```bash
git add compose.yaml compose.pilot.yaml tests/test_ops_scripts.py
git commit -m "feat: restart Compose db, app, and pilot unless stopped"
```

---

### Task 2: Backup / restore scripts + gitignore

**Files:**
- Create: `scripts/backup-postgres.sh`
- Create: `scripts/restore-postgres.sh`
- Modify: `.gitignore`
- Extend: `tests/test_ops_scripts.py`

**Interfaces:**
- `scripts/backup-postgres.sh` → writes `backups/dialectic-YYYYMMDD-HHMMSS.sql.gz`
- `scripts/restore-postgres.sh --yes backups/….sql.gz` → restores into Compose db
- Without `--yes`, restore exits non-zero with a message

- [ ] **Step 1: Failing tests for script presence**

```python
def test_backup_restore_scripts_exist(self):
    backup = ROOT / "scripts" / "backup-postgres.sh"
    restore = ROOT / "scripts" / "restore-postgres.sh"
    self.assertTrue(backup.is_file())
    self.assertTrue(restore.is_file())
    self.assertTrue(backup.stat().st_mode & 0o111)
    self.assertTrue(restore.stat().st_mode & 0o111)

def test_backups_dir_gitignored(self):
    text = (ROOT / ".gitignore").read_text()
    self.assertRegex(text, r"(?m)^backups/$")
```

- [ ] **Step 2: RED**

- [ ] **Step 3: Implement scripts**

`scripts/backup-postgres.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
mkdir -p backups
stamp="$(date +%Y%m%d-%H%M%S)"
out="backups/dialectic-${stamp}.sql.gz"
docker compose exec -T db pg_dump -U dialectic dialectic | gzip -c > "$out"
echo "Wrote $out"
```

`scripts/restore-postgres.sh`:

```bash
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
```

`chmod +x` both. Append to `.gitignore`:

```
backups/
```

- [ ] **Step 4: Optional smoke** (if Compose db up): run backup once; do **not** restore against a shared DB in CI without a disposable database.

- [ ] **Step 5: Commit**

```bash
git commit -m "feat: add Postgres backup and restore scripts"
```

---

### Task 3: DEVELOPMENT docs

**Files:**
- Modify: `docs/DEVELOPMENT.md`

- [ ] **Step 1: Add section after multi-project Compose intro**

Cover:

1. `restart: unless-stopped` on db/app (and pilot file)
2. Backup: `./scripts/backup-postgres.sh`；保管 `PLATFORM_SETTINGS_KEY` 與備份分開
3. Restore drill: stop app → `./scripts/restore-postgres.sh --yes backups/…` → start app
4. Thin verification: `TEST_PLATFORM_POSTGRES=1 uv run python -m unittest tests.test_platform_postgres tests.test_checkpointing -v`；註明 CI unittest job 已設 `TEST_PLATFORM_POSTGRES=1`

- [ ] **Step 2: Commit**

```bash
git commit -m "docs: document Compose restart, backup drill, and Postgres tests"
```

---

### Task 4: Ruff + CI

**Files:**
- Modify: `pyproject.toml` — dependency group `dev` with ruff; `[tool.ruff]`
- Modify: `uv.lock`
- Modify: `.github/workflows/ci.yml`
- Fix: only the ruff violations needed to go green

**Interfaces:**
- `uv sync --locked --group dev` (or `uv sync --locked --all-groups` if that is the project pattern)
- CI: `uv run --group dev ruff check src tests` then existing unittest

- [ ] **Step 1: Add ruff and run check locally**

```toml
[dependency-groups]
dev = [
  "ruff>=0.11,<1",
]

[tool.ruff]
target-version = "py311"
src = ["src", "tests"]

[tool.ruff.lint]
# Start with a lean set if needed; expand only when green is easy.
select = ["E", "F", "I"]
```

```bash
uv lock
uv sync --locked --group dev
uv run --group dev ruff check src tests
```

- [ ] **Step 2: Fix or narrow until `ruff check` exits 0**

Prefer `ruff check --fix` for safe autofixes; avoid drive-by refactors.

- [ ] **Step 3: Update CI**

```yaml
      - run: uv sync --locked --group dev
      - run: uv run --group dev ruff check src tests
      - run: uv sync --locked
      - run: PYTHONPATH=src uv run --locked python -m unittest discover -s tests -v
```

Or single `uv sync --locked --all-groups` if lockfile supports it cleanly — pick one approach and stick to it.

- [ ] **Step 4: Full unittest**

`uv run python -m unittest discover -s tests -q`  
Expected: OK

- [ ] **Step 5: Commit**

```bash
git commit -m "ci: add ruff check to the unittest workflow"
```

---

### Task 5: Final verification

- [ ] **Step 1:** `uv run python -m unittest discover -s tests -q`
- [ ] **Step 2:** `uv run --group dev ruff check src tests`
- [ ] **Step 3:** `docker compose -f compose.yaml config` shows restart on db/app (if docker available)
- [ ] **Step 4:** Stop for human push／PR (finishing-a-development-branch)

---

## Spec coverage

| Spec item | Task |
|---|---|
| Compose restart | 1 |
| Backup/restore scripts + gitignore | 2 |
| DEVELOPMENT docs + thin Postgres note | 3 |
| Ruff + CI | 4 |
| Acceptance / verify | 5 |

## Placeholder scan

No TBD. Ruff rule set may be narrowed in Task 4 if E/F/I is too noisy — document the final `select=` in the commit body.
