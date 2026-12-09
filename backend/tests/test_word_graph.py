from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.app.db import get_word_graph_node
from backend.pipeline import ImportReport, _parse_word_graph
from backend.sqlite import open_connection


class WordGraphParserTests(unittest.TestCase):
    def parse(self, content: str):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "word-graph.md").write_text(content, encoding="utf-8")
            report = ImportReport()
            edges = _parse_word_graph(root, report)
        return edges, report

    def test_parses_a_navigable_chain_with_arbitrary_nodes(self) -> None:
        edges, report = self.parse("auto - autossa / autoon\nautossa - autossani / autossasi\n")

        self.assertEqual([(edge.source, edge.target) for edge in edges], [
            ("auto", "autossa"), ("auto", "autoon"),
            ("autossa", "autossani"), ("autossa", "autossasi"),
        ])
        self.assertEqual(report.fatal_errors, [])

    def test_rejects_duplicate_sources_self_links_and_cycles(self) -> None:
        _, report = self.parse("a - b\na - c\nb - b / c\nc - d\nd - a\n")

        self.assertTrue(any("already defined" in error for error in report.fatal_errors))
        self.assertTrue(any("cannot link 'b' to itself" in error for error in report.fatal_errors))
        self.assertTrue(any("graph cycle detected" in error for error in report.fatal_errors))


class WordGraphStorageTests(unittest.TestCase):
    def test_returns_dictionary_glosses_only_and_marks_navigable_children(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            content_path = Path(directory) / "content.sqlite"
            with open_connection(content_path) as connection:
                connection.executescript("""
                    CREATE TABLE vocabulary (id INTEGER PRIMARY KEY, finnish TEXT NOT NULL UNIQUE);
                    CREATE TABLE vocabulary_meanings (vocabulary_id INTEGER NOT NULL, meaning TEXT NOT NULL, ordinal INTEGER NOT NULL);
                    CREATE TABLE word_graph_edges (source TEXT NOT NULL, source_casefold TEXT NOT NULL, target TEXT NOT NULL, target_casefold TEXT NOT NULL, ordinal INTEGER NOT NULL);
                """)
                connection.execute("INSERT INTO vocabulary VALUES (1, 'auto')")
                connection.execute("INSERT INTO vocabulary_meanings VALUES (1, 'car', 0)")
                connection.executemany(
                    "INSERT INTO word_graph_edges VALUES (?, ?, ?, ?, ?)",
                    [
                        ("root", "root", "auto", "auto", 0),
                        ("root", "root", "autossa", "autossa", 1),
                        ("auto", "auto", "auton", "auton", 0),
                    ],
                )

            node = get_word_graph_node(content_path, "ROOT")

        self.assertEqual(node, {
            "finnish": "root",
            "children": [
                {"finnish": "auto", "meanings": ["car"], "navigable": True},
                {"finnish": "autossa", "meanings": [], "navigable": False},
            ],
        })
