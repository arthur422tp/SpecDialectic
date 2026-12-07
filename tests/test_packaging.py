import unittest
from pathlib import Path
import tomllib


class PackagingTests(unittest.TestCase):
    def test_pyproject_name_and_scripts(self):
        data = tomllib.loads(Path("pyproject.toml").read_text())
        self.assertEqual(data["project"]["name"], "specdialectic")
        self.assertIn("build-system", data)
        scripts = data["project"]["scripts"]
        self.assertEqual(scripts["specdialectic"], "discovery.runner:main")
        self.assertEqual(scripts["specdialectic-platform-db"], "discovery.platform_db:main")

    def test_license_file_exists(self):
        text = Path("LICENSE").read_text()
        self.assertIn("MIT License", text)


if __name__ == "__main__":
    unittest.main()
