from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.tildemodel_filter import filter_tildemodel, run_filter


class TildeModelFilterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.frequency_path = self.root / "fi_50k.txt"
        self.source_path = self.root / "tildemodel.txt"
        self.frequency_path.write_text("minä 10\nolen 9\nkotona 8\nhän 7\non 6\nystävä 5\n", encoding="utf-8")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_keeps_short_common_ordinary_sentences_and_merges_translations(self) -> None:
        self.source_path.write_text(
            "Minä olen kotona. - I am at home.\n"
            "Minä olen kotona. - I am home.\n"
            "Hän on ystävä. - He is a friend.\n"
            "1 artikla on täällä. - Article 1 is here.\n"
            "Minä olen kotona - I am at home.\n"
            "EU on kotona. - The EU is home.\n"
            "Minä olen harvinainen. - I am rare.\n",
            encoding="utf-8",
        )

        sentences, report = filter_tildemodel(self.frequency_path, self.source_path, max_tokens=4, top_rank=10)

        self.assertEqual(sentences, {"Minä olen kotona.": ["I am at home.", "I am home."], "Hän on ystävä.": ["He is a friend."]})
        self.assertEqual(report.accepted_pair_count, 3)
        self.assertEqual(report.rejected_structure_count, 3)
        self.assertEqual(report.rejected_frequency_count, 1)
        self.assertEqual(report.duplicate_sentence_count, 1)

    def test_writes_a_report_and_refuses_to_overwrite(self) -> None:
        self.source_path.write_text("Minä olen kotona. - I am at home.\n", encoding="utf-8")
        output = self.root / "sentences" / "tildemodel-simple.txt"
        report = self.root / "reports" / "tildemodel-filter-report.md"

        result = run_filter(self.frequency_path, self.source_path, output, report)

        self.assertEqual(result.accepted_pair_count, 1)
        self.assertEqual(output.read_text(encoding="utf-8"), "Minä olen kotona. - I am at home.\n")
        self.assertIn("# TildeMODEL sentence filter report", report.read_text(encoding="utf-8"))
        with self.assertRaises(FileExistsError):
            run_filter(self.frequency_path, self.source_path, output, report)


if __name__ == "__main__":
    unittest.main()
