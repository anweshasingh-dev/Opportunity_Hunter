"""Additive migrations preserve existing rows and reach the current schema."""

import sqlite3
import tempfile
import unittest
from importlib.resources import files
from pathlib import Path

from opportunity_hunter.infrastructure.persistence.database import Database


class MigrationUpgradeTests(unittest.TestCase):
    def test_version_six_database_upgrades_without_losing_rows(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "upgrade.db"
            migrations = files(
                "opportunity_hunter.infrastructure.persistence"
            ).joinpath("migrations")
            connection = sqlite3.connect(path)
            try:
                for version in range(1, 7):
                    script = next(
                        item for item in migrations.iterdir()
                        if item.name.startswith(f"{version:03d}_")
                    )
                    connection.executescript(script.read_text(encoding="utf-8"))
                connection.execute(
                    "INSERT INTO profiles (id, version, payload) VALUES (?, ?, ?)",
                    ("profile-existing", 1, "{}"),
                )
                connection.execute("PRAGMA user_version = 6")
                connection.commit()
            finally:
                connection.close()

            Database(path).initialize()

            connection = sqlite3.connect(path)
            try:
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                rows = connection.execute(
                    "SELECT id, version FROM profiles",
                ).fetchall()
                tables = {
                    row[0] for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type = 'table'",
                    )
                }
            finally:
                connection.close()

            self.assertEqual(version, 10)
            self.assertEqual(rows, [("profile-existing", 1)])
            self.assertTrue({"profile_preferences", "reminder_proposals"} <= tables)


if __name__ == "__main__":
    unittest.main()
