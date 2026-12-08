from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.app.auth import create_user, initialize as initialize_accounts
from backend.app.db import initialize_progress_database, record_answer, set_current_user_id
from backend.app.models import CardReference
from backend.sqlite import open_connection


class UnifiedUserDatabaseTests(unittest.TestCase):
    def test_progress_is_isolated_inside_one_user_database(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "users.sqlite"
            initialize_progress_database(path)
            initialize_accounts(path)
            first = create_user(path, "first", "first-password")
            second = create_user(path, "second", "second-password")
            card = CardReference(type="vocabulary", base_word="talo", target_form="")

            first_token = set_current_user_id(first.id)
            try:
                record_answer(path, card, "first-attempt", True, 0)
            finally:
                set_current_user_id(None, first_token)

            second_token = set_current_user_id(second.id)
            try:
                result = record_answer(path, card, "second-attempt", False, 0)
            finally:
                set_current_user_id(None, second_token)

            self.assertEqual(result["score_before"], 0)
            with open_connection(path) as database:
                rows = database.execute(
                    "SELECT user_id, score FROM card_progress WHERE base_word = ? ORDER BY user_id", ("talo",)
                ).fetchall()
            self.assertEqual(rows, [(first.id, 1), (second.id, 0)])

    def test_initialization_enables_wal_mode(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "users.sqlite"
            initialize_progress_database(path)
            with open_connection(path) as database:
                self.assertEqual(database.execute("PRAGMA journal_mode").fetchone()[0], "wal")

