from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend.app.db import acknowledge_active_path_set_completion, get_active_path_set_completion_notice, initialize_progress_database
from backend.sqlite import open_connection


class PathSetCompletionNoticeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.content = root / "content.sqlite"
        self.progress = root / "users.sqlite"
        initialize_progress_database(self.progress)
        with open_connection(self.content) as connection:
            connection.executescript("""
                CREATE TABLE vocabulary (id INTEGER PRIMARY KEY, finnish TEXT NOT NULL, meaning_quizzable INTEGER NOT NULL);
                CREATE TABLE word_forms (vocabulary_id INTEGER NOT NULL, card_key TEXT NOT NULL);
                CREATE TABLE learning_sets (key TEXT PRIMARY KEY, title TEXT NOT NULL);
                CREATE TABLE learning_set_words (set_key TEXT NOT NULL, vocabulary_id INTEGER NOT NULL);
                CREATE TABLE learning_paths (key TEXT PRIMARY KEY, grammar_thresholds_json TEXT NOT NULL);
                CREATE TABLE learning_path_sets (path_key TEXT NOT NULL, set_key TEXT NOT NULL, ordinal INTEGER NOT NULL);
            """)
            connection.executemany("INSERT INTO vocabulary VALUES (?, ?, 1)", [(index, f"word-{index}") for index in range(1, 21)])
            connection.executemany("INSERT INTO learning_sets VALUES (?, ?)", [("first", "First set"), ("second", "Second set")])
            connection.executemany("INSERT INTO learning_set_words VALUES (?, ?)", [("first", index) for index in range(1, 11)] + [("second", index) for index in range(11, 21)])
            connection.execute("INSERT INTO learning_paths VALUES ('path', '[1]')")
            connection.executemany("INSERT INTO learning_path_sets VALUES ('path', ?, ?)", [("first", 0), ("second", 1)])
        with open_connection(self.progress) as connection:
            connection.execute("INSERT INTO active_learning_path (user_id, singleton, path_key, set_key) VALUES (1, 1, 'path', 'first')")
            connection.executemany(
                "INSERT INTO card_progress (user_id, card_type, base_word, target_form, score) VALUES (1, 'vocabulary', ?, '', 2)",
                [(f"word-{index}",) for index in range(1, 8)],
            )

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_completed_active_path_set_returns_next_step_notice(self) -> None:
        notice = get_active_path_set_completion_notice(self.content, self.progress)

        self.assertEqual(notice, {
            "path_key": "path", "set_key": "first", "set_title": "First set",
            "next_set_key": "second", "next_set_title": "Second set",
        })

    def test_acknowledged_notice_does_not_repeat(self) -> None:
        self.assertTrue(acknowledge_active_path_set_completion(self.content, self.progress, "path", "first"))

        self.assertIsNone(get_active_path_set_completion_notice(self.content, self.progress))

    def test_incomplete_or_non_current_set_has_no_notice(self) -> None:
        with open_connection(self.progress) as connection:
            connection.execute("UPDATE card_progress SET score = 0 WHERE base_word = 'word-7'")
        self.assertIsNone(get_active_path_set_completion_notice(self.content, self.progress))

        with open_connection(self.progress) as connection:
            connection.execute("UPDATE card_progress SET score = 2 WHERE base_word = 'word-7'")
            connection.execute("UPDATE active_learning_path SET set_key = 'second' WHERE user_id = 1")
        self.assertIsNone(get_active_path_set_completion_notice(self.content, self.progress))

    def test_final_completed_set_has_no_advance_target(self) -> None:
        with open_connection(self.progress) as connection:
            connection.executemany(
                "INSERT INTO card_progress (user_id, card_type, base_word, target_form, score) VALUES (1, 'vocabulary', ?, '', 2)",
                [(f"word-{index}",) for index in range(11, 18)],
            )
            connection.execute("UPDATE active_learning_path SET set_key = 'second' WHERE user_id = 1")

        notice = get_active_path_set_completion_notice(self.content, self.progress)

        self.assertEqual(notice["set_title"], "Second set")
        self.assertIsNone(notice["next_set_key"])
        self.assertIsNone(notice["next_set_title"])
