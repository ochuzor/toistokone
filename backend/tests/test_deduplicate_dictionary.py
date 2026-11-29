from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.deduplicate_dictionary import deduplicate_dictionary, deduplicate_file


class DeduplicateDictionaryTests(unittest.TestCase):
    def test_merges_distinct_meanings_and_preserves_first_entry_position(self) -> None:
        result = deduplicate_dictionary(
            "# Dictionary\nfirst - one\n\nsecond - two\nfirst - one / extra\nthird - three\nfirst - final\n"
        )

        self.assertEqual(
            result.content,
            "# Dictionary\nfirst - one / extra / final\n\nsecond - two\nthird - three\n",
        )
        self.assertEqual((result.duplicate_headwords, result.removed_lines, result.merged_meanings), (1, 2, 2))

    def test_rejects_malformed_entries_before_rewriting(self) -> None:
        with self.assertRaisesRegex(ValueError, "line 2: expected exactly one"):
            deduplicate_dictionary("word - meaning\nbad - entry - format\n")

    def test_apply_creates_backup_only_when_duplicates_are_removed(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            dictionary = root / "dictionary.txt"
            backup = root / "backup.txt"
            dictionary.write_text("sana - word\nsana - term\n", encoding="utf-8")

            result = deduplicate_file(dictionary, backup, apply=True)

            self.assertEqual(result.removed_lines, 1)
            self.assertEqual(backup.read_text(encoding="utf-8"), "sana - word\nsana - term\n")
            self.assertEqual(dictionary.read_text(encoding="utf-8"), "sana - word / term\n")
