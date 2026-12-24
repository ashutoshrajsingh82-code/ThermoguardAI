"""Deployment configuration and degraded-health checks without a network loop."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from pydantic import ValidationError
from alembic.config import Config
from alembic.script import ScriptDirectory

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.core.config import Settings, settings
from app.main import health, liveness


class DeploymentReadinessTests(unittest.TestCase):
    def test_database_timeouts_are_bounded_and_configurable(self):
        configured = Settings(
            database_url="postgresql+psycopg://test:test@localhost/test",
            database_connect_timeout_seconds=5,
            database_pool_timeout_seconds=4,
        )
        self.assertEqual(configured.database_connect_timeout_seconds, 5)
        self.assertEqual(configured.database_pool_timeout_seconds, 4)
        self.assertGreaterEqual(settings.database_connect_timeout_seconds, 1)
        self.assertLessEqual(settings.database_connect_timeout_seconds, 30)

    def test_database_url_scheme_is_validated(self):
        with self.assertRaises(ValidationError):
            Settings(database_url="sqlite:///unsupported.db")

    def test_migration_graph_resolves_from_repository_root(self):
        config = Config(str(ROOT / "backend" / "alembic.ini"))
        scripts = ScriptDirectory.from_config(config)
        self.assertEqual(scripts.get_current_head(), "0001_initial")

    def test_liveness_does_not_depend_on_database(self):
        with patch("app.main.engine") as database_engine:
            database_engine.connect.side_effect = AssertionError("liveness must not connect to DB")
            response = liveness()
        self.assertEqual(response["api"], "available")
        self.assertEqual(response["status"], "ok")

    def test_missing_database_configuration_reports_degraded(self):
        with patch("app.main.engine", None):
            response = health()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.body, b'{"status":"degraded","database":"unavailable"}')

    def test_database_health_is_degraded_without_exposing_connection_details(self):
        with patch("app.main.engine") as database_engine:
            database_engine.connect.side_effect = OSError("database unavailable")
            response = health()
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.body, b'{"status":"degraded","database":"unavailable"}')
        self.assertNotIn(b"postgresql", response.body)


if __name__ == "__main__":
    unittest.main()
