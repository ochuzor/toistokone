from __future__ import annotations

import sqlite3
import tempfile
import unittest
from collections import OrderedDict
from pathlib import Path

from backend.app.db import get_word_connection_interlude, initialize_progress_database, mark_word_connection_prompted
from backend.pipeline import ImportReport, _parse_word_connections
from backend.sqlite import open_connection


class WordConnectionPipelineTests(unittest.TestCase):
    def test_parses_curated_relationships(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            connections = root / "word-connections"
            connections.mkdir()
            (connections / "raha.md").write_text(
                "---\nid: raha-network\ntype: network\n---\n\n# Raha-related words\n\n- raha -> rahaton\n",
                encoding="utf-8",
            )
            report = ImportReport()
            parsed = _parse_word_connections(root, OrderedDict({"raha": ["money"], "rahaton": ["penniless"]}), report)

        self.assertEqual(parsed[0].key, "raha-network")
        self.assertEqual(parsed[0].edges, (("raha", "rahaton"),))
        self.assertEqual(report.fatal_errors, [])

    def test_rejects_relationship_words_absent_from_dictionary(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            connections = root / "word-connections"
            connections.mkdir()
            (connections / "raha.md").write_text(
                "---\nid: raha-network\n---\n\n# Raha-related words\n\n- raha -> rahaton\n",
                encoding="utf-8",
            )
            report = ImportReport()
            _parse_word_connections(root, OrderedDict({"raha": ["money"]}), report)

        self.assertIn("word-connection word 'rahaton' is missing from dictionary.txt", report.fatal_errors[0])


class WordConnectionExposureTests(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.content = root / "content.sqlite"
        self.progress = root / "users.sqlite"
        initialize_progress_database(self.progress)
        with open_connection(self.content) as connection:
            connection.executescript("""
                CREATE TABLE vocabulary (id INTEGER PRIMARY KEY, finnish TEXT NOT NULL UNIQUE);
                CREATE TABLE vocabulary_meanings (vocabulary_id INTEGER NOT NULL, meaning TEXT NOT NULL, ordinal INTEGER NOT NULL);
                CREATE TABLE word_connection_groups (key TEXT PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL);
                CREATE TABLE word_connection_edges (group_key TEXT NOT NULL, source_vocabulary_id INTEGER NOT NULL, target_vocabulary_id INTEGER NOT NULL, ordinal INTEGER NOT NULL);
            """)
            connection.executemany("INSERT INTO vocabulary (id, finnish) VALUES (?, ?)", [(1, "raha"), (2, "rahaton"), (3, "rahasto")])
            connection.executemany("INSERT INTO vocabulary_meanings VALUES (?, ?, ?)", [(2, "penniless", 0), (3, "fund", 0)])
            connection.executemany("INSERT INTO word_connection_groups VALUES (?, ?, ?)", [("first", "First", "network"), ("second", "Second", "pattern")])
            connection.executemany("INSERT INTO word_connection_edges VALUES (?, ?, ?, ?)", [("first", 1, 2, 0), ("second", 1, 3, 0)])
        with open_connection(self.progress) as connection:
            connection.execute("INSERT INTO card_progress (user_id, card_type, base_word, target_form, score) VALUES (1, 'vocabulary', 'raha', '', 3)")
            connection.executemany(
                "INSERT INTO practice_attempts (user_id, attempt_id, card_type, base_word, target_form, correct, score_before, score_after, answered_at) VALUES (1, ?, 'vocabulary', 'raha', '', 1, 2, 3, '2026-01-01T00:00:00+00:00')",
                [(f"attempt-{index}",) for index in range(20)],
            )

    def tearDown(self) -> None:
        self.directory.cleanup()

    def test_only_mastered_sources_unlock_and_related_words_include_meanings(self) -> None:
        connection = get_word_connection_interlude(self.content, self.progress)

        self.assertEqual(connection, {
            "key": "first", "title": "First", "kind": "network",
            "relationships": [{"source": "raha", "target": "rahaton", "meanings": ["penniless"]}],
        })

    def test_prompt_history_spaces_and_rotates_exposures(self) -> None:
        self.assertTrue(mark_word_connection_prompted(self.content, self.progress, "first"))

        connection = get_word_connection_interlude(self.content, self.progress)

        self.assertEqual(connection["key"], "second")
        self.assertTrue(mark_word_connection_prompted(self.content, self.progress, "second"))
        self.assertIsNone(get_word_connection_interlude(self.content, self.progress))
