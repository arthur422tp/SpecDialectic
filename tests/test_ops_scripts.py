import gzip
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def service_keys(text: str, name: str) -> dict[str, str]:
    """Top-level keys of one Compose service (indent 4), not nested keys."""
    lines = text.splitlines()
    header = f"  {name}:"
    try:
        start = lines.index(header) + 1
    except ValueError as exc:
        raise AssertionError(f"missing service {name}") from exc
    keys: dict[str, str] = {}
    for line in lines[start:]:
        if line.startswith("  ") and not line.startswith("    "):
            break
        if line and not line[0].isspace():
            break
        if line.startswith("    ") and not line.startswith("     "):
            key, _, value = line.strip().partition(":")
            keys[key] = value.strip()
    return keys


class OpsScriptsTests(unittest.TestCase):
    def test_compose_platform_restart_policies(self):
        text = (ROOT / "compose.yaml").read_text()
        services = {name: service_keys(text, name) for name in ("db", "app", "migrate")}
        self.assertEqual(services["db"]["restart"], "unless-stopped")
        self.assertEqual(services["app"]["restart"], "unless-stopped")
        self.assertNotIn("restart", services["migrate"])

    def test_compose_pilot_restart_policy(self):
        text = (ROOT / "compose.pilot.yaml").read_text()
        self.assertEqual(service_keys(text, "pilot")["restart"], "unless-stopped")

    def test_backup_restore_scripts_exist(self):
        backup = ROOT / "scripts" / "backup-postgres.sh"
        restore = ROOT / "scripts" / "restore-postgres.sh"
        self.assertTrue(backup.is_file())
        self.assertTrue(restore.is_file())
        self.assertTrue(backup.stat().st_mode & 0o111)
        self.assertTrue(restore.stat().st_mode & 0o111)

    def test_backup_script_contract(self):
        text = (ROOT / "scripts" / "backup-postgres.sh").read_text()
        self.assertIn("pg_dump", text)
        self.assertIn("--clean", text)
        self.assertIn("--if-exists", text)
        self.assertIn("gzip", text)
        self.assertIn("backups/dialectic-", text)

    def test_restore_script_contract(self):
        text = (ROOT / "scripts" / "restore-postgres.sh").read_text()
        self.assertIn("--yes", text)
        self.assertIn("Refusing to restore without --yes", text)
        self.assertIn("docker compose exec -T db psql", text)
        self.assertIn("--single-transaction", text)
        self.assertIn("Refusing to restore more than one file", text)

    def test_backups_dir_gitignored(self):
        text = (ROOT / ".gitignore").read_text()
        self.assertRegex(text, r"(?m)^backups/$")

    def test_restore_refuses_without_yes(self):
        restore = ROOT / "scripts" / "restore-postgres.sh"
        with tempfile.TemporaryDirectory() as tmp:
            fixture = Path(tmp) / "tiny.sql.gz"
            with gzip.open(fixture, "wb") as handle:
                handle.write(b"SELECT 1;\n")
            proc = subprocess.run(
                [str(restore), str(fixture)],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("without --yes", (proc.stdout + proc.stderr).lower())

    def test_restore_refuses_more_than_one_file(self):
        restore = ROOT / "scripts" / "restore-postgres.sh"
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name in ("a.sql.gz", "b.sql.gz"):
                fixture = Path(tmp) / name
                with gzip.open(fixture, "wb") as handle:
                    handle.write(b"SELECT 1;\n")
                paths.append(str(fixture))
            proc = subprocess.run(
                ["/bin/bash", str(restore), "--yes", *paths],
                capture_output=True,
                text=True,
                check=False,
                env={"PATH": tmp},
            )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("more than one file", (proc.stdout + proc.stderr).lower())


if __name__ == "__main__":
    unittest.main()
