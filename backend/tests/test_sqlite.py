from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.sqlite import open_connection


class OpenConnectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "test.sqlite"

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_commits_and_closes_after_a_successful_context(self) -> None:
        with open_connection(self.path) as connection:
            connection.execute("CREATE TABLE values_table (value TEXT NOT NULL)")
            connection.execute("INSERT INTO values_table VALUES ('saved')")

        with self.assertRaises(sqlite3.ProgrammingError):
            connection.execute("SELECT 1")
        with open_connection(self.path) as verification:
            self.assertEqual(verification.execute("SELECT value FROM values_table").fetchone()[0], "saved")

    def test_rolls_back_and_closes_after_an_error(self) -> None:
        with open_connection(self.path) as connection:
            connection.execute("CREATE TABLE values_table (value TEXT NOT NULL)")
        with self.assertRaisesRegex(RuntimeError, "stop"):
            with open_connection(self.path) as connection:
                connection.execute("INSERT INTO values_table VALUES ('discarded')")
                raise RuntimeError("stop")

        with open_connection(self.path) as verification:
            self.assertEqual(verification.execute("SELECT value FROM values_table").fetchall(), [])
