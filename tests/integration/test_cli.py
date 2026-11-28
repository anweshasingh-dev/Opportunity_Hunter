"""User-facing commands and persistence across independent Python processes."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.support import PROJECT_ROOT


class CliTests(unittest.TestCase):
    def test_two_processes_reload_data_without_duplicate_bookmarks(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            command = [
                sys.executable, "-m", "opportunity_hunter",
                "--db", str(Path(directory) / "demo.db"),
                "--category", "internship", "--json",
            ]
            results = [
                subprocess.run(command, cwd=PROJECT_ROOT, capture_output=True, text=True, check=True)
                for _ in range(2)
            ]
            first, second = (json.loads(result.stdout) for result in results)
            self.assertEqual(first["saved_matches"], 1)
            self.assertEqual(second["saved_matches"], 1)
            self.assertEqual(len(first["evaluations"]), 4)
            self.assertEqual(
                {item["status"] for item in first["evaluations"]}, {"eligible", "ineligible"}
            )
            self.assertNotEqual(
                first["evaluations"][0]["id"], second["evaluations"][0]["id"]
            )

    def test_timezone_is_required_and_does_not_create_a_database(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database_path = Path(directory) / "demo.db"
            result = subprocess.run(
                [sys.executable, "-m", "opportunity_hunter", "--db", str(database_path),
                 "--as-of", "2026-11-28T15:00:00"],
                cwd=PROJECT_ROOT, capture_output=True, text=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("timezone", result.stderr)
            self.assertFalse(database_path.exists())
