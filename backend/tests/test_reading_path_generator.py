from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from backend.reading_path_generator import generate
from backend.tests.kaikki_fixture import write_kaikki


class ReadingPathGeneratorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        (self.root / "reading-texts").mkdir()
        (self.root / "frequency").mkdir()
        (self.root / "frequency" / "fi_50k.txt").write_text("talo 100\njoka 90\ntukiliitto 80\nverkkotyöpaja 70\n", encoding="utf-8")
        (self.root / "dictionary.txt").write_text(
            "talo - house\ntänä vuonna - this year\njoka - who / which\ntukiliitto - Support Association\nverkkotyöpaja - online workshop\n",
            encoding="utf-8",
        )
        write_kaikki(self.root)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def write_source(self, metadata: str) -> Path:
        source = self.root / "reading-texts" / "sample.md"
        source.write_text(
            f"---\nid: sample\n{metadata}---\n\n# Sample\n\n1.12.2026\n\nTänä vuonna talo. Verkkotyöpajoja joilla Tukiliiton. Pohjois-Karjalan tukiliitto.fi\n",
            encoding="utf-8",
        )
        return source

    def test_generates_with_phrases_explicit_resolutions_and_ignored_non_vocabulary_content(self) -> None:
        source = self.write_source(
            "source: Example publication\nresolve: verkkotyöpajoja -> verkkotyöpaja\nresolve: joilla -> joka\nresolve: tukiliiton -> tukiliitto\n"
        )

        output = generate(self.root, source)

        self.assertEqual(output, self.root / "generated-reading-content" / "sample")
        reading_text = (output / "reading-text.md").read_text(encoding="utf-8")
        self.assertIn("source: Example publication", reading_text)
        words = (output / "learning-sets" / "01.md").read_text(encoding="utf-8")
        self.assertIn("- tänä vuonna", words)
        self.assertNotIn("- tänä\n", words)
        report = (self.root / "reports" / "reading-path-sample.md").read_text(encoding="utf-8")
        self.assertIn("# Ignored non-vocabulary content", report)
        self.assertIn("1.12.2026 — numeric date or number", report)
        self.assertIn("tukiliitto.fi — web address or domain", report)
        self.assertIn("Pohjois-Karjalan — capitalized hyphenated proper-name compound", report)
        self.assertNotIn("# Manual review needed", report)
        self.assertNotIn("vesa - A new shoot", report)
        self.assertNotIn("\nNone\n\n# Suggested additions", report)

    def test_unknown_resolution_target_blocks_generation_without_replacing_existing_output(self) -> None:
        output = self.root / "generated-reading-content" / "sample"
        output.mkdir(parents=True)
        (output / "kept.txt").write_text("keep", encoding="utf-8")
        source = self.write_source("resolve: joilla -> missing-word\n")

        self.assertIsNone(generate(self.root, source))

        self.assertEqual((output / "kept.txt").read_text(encoding="utf-8"), "keep")
        report = (self.root / "reports" / "reading-path-sample.md").read_text(encoding="utf-8")
        self.assertIn("resolve target 'missing-word' is not in dictionary.txt", report)


if __name__ == "__main__":
    unittest.main()
