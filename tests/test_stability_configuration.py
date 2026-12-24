"""Regression checks for the supported project Python environment."""
from pathlib import Path
import re
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]


def pinned_requirements(path: Path) -> dict[str, str]:
    result = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        match = re.match(r"^([A-Za-z0-9_.-]+)(?:\[[^]]+\])?==([^;\s]+)", line)
        if match:
            result[re.sub(r"[-_.]+", "-", match.group(1)).lower()] = match.group(2)
    return result


class StabilityConfigurationTests(unittest.TestCase):
    def test_root_and_backend_manifests_have_matching_backend_pins(self):
        root = pinned_requirements(ROOT / "requirements.txt")
        backend = pinned_requirements(ROOT / "backend" / "requirements.txt")
        for package, version in backend.items():
            with self.subTest(package=package):
                self.assertEqual(root.get(package), version)
        self.assertIn("psycopg", root)

    def test_test_interpreter_is_project_virtual_environment(self):
        expected = ROOT / ".venv" / "Scripts" / "python.exe"
        self.assertEqual(str(Path(sys.executable).resolve()).casefold(), str(expected.resolve()).casefold())


if __name__ == "__main__":
    unittest.main()
