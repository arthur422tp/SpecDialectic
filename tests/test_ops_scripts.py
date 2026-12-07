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


if __name__ == "__main__":
    unittest.main()
