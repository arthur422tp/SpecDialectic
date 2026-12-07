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
