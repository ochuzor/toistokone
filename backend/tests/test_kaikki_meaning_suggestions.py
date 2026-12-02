from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from backend.kaikki_meaning_suggestions import _clean_gloss, generate_learning_set_suggestions, generate_suggestions, render_dictionary_lines, render_learning_set_dictionary_lines, render_learning_set_suggestions, render_suggestions


class MeaningSuggestionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(); self.root = Path(self.temp.name)
        self.frequency = self.root / "frequency.txt"; self.dictionary = self.root / "dictionary.txt"
        (self.root / "lexicon").mkdir(); self.kaikki = self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl"
        self.frequency.write_text("on 100\nuusi 90\nvanha 80\nmuoto 70\n", encoding="utf-8")
        self.dictionary.write_text("olla - to be\n", encoding="utf-8")
        entries = [
            {"word": "olla", "lang_code": "fi", "senses": [{"glosses": ["to be"]}], "forms": [{"form": "on", "source": "conjugation", "tags": ["present"]}]},
            {"word": "uusi", "lang_code": "fi", "senses": [{"glosses": ["new", "fresh", "new"]}]},
            {"word": "vanha", "lang_code": "fi", "senses": [{"glosses": ["old"], "tags": ["archaic"]}]},
            {"word": "muoto", "lang_code": "fi", "senses": [{"form_of": ["muoto"]}]},
        ]
        self.kaikki.write_text("".join(json.dumps(item) + "\n" for item in entries), encoding="utf-8")

    def tearDown(self) -> None: self.temp.cleanup()

    def test_normalizes_forms_excludes_known_and_filters_unusable_senses(self) -> None:
        suggestions = generate_suggestions(self.frequency, self.dictionary, self.kaikki, limit=5)
        self.assertEqual(suggestions, [type(suggestions[0])(2, "uusi", ("new", "fresh"))])

    def test_limit_and_markdown_rendering(self) -> None:
        suggestions = generate_suggestions(self.frequency, self.dictionary, self.kaikki, limit=1)
        self.assertEqual(len(suggestions), 1)
        self.assertIn("uusi — new / fresh", render_suggestions(suggestions, 1))
        self.assertEqual(render_dictionary_lines(suggestions), "uusi - new / fresh\n")

    def test_removes_parenthetical_editorial_detail_before_deduplication(self) -> None:
        self.assertEqual(_clean_gloss("clear (not dark; see usage notes)"), "clear")
        self.assertEqual(_clean_gloss("(see usage notes)"), "")
        self.assertEqual(_clean_gloss("clear (a (nested) note)"), "clear")

    def test_reports_scan_progress_only_when_requested(self) -> None:
        progress: list[str] = []
        generate_suggestions(self.frequency, self.dictionary, self.kaikki, limit=1, progress=progress.append)
        self.assertEqual(progress[:3], ["Reading frequency list", "Reading dictionary", "Reading Kaikki meanings"])
        self.assertIn("Kaikki meaning scan: complete", progress)

    def test_learning_set_suggestions_separate_headwords_forms_and_manual_review(self) -> None:
        (self.root / "learning-sets").mkdir()
        (self.root / "learning-sets" / "chapter.md").write_text(
            "---\nid: chapter\n---\n\n# Chapter\n\n"
            "- uusi\n- talossa\n- vanhaa\n- mita\n- ei mitään\n- muotoa\n- unknown\n",
            encoding="utf-8",
        )
        self.dictionary.write_text("talo - house\n", encoding="utf-8")
        entries = [
            {"word": "uusi", "lang_code": "fi", "senses": [{"glosses": ["new"]}]},
            {"word": "talo", "lang_code": "fi", "senses": [{"glosses": ["house"]}], "forms": [{"form": "talossa", "source": "declension"}]},
            {"word": "vanha", "lang_code": "fi", "senses": [{"glosses": ["old"]}], "forms": [{"form": "vanhaa", "source": "declension"}]},
            {"word": "mitä", "lang_code": "fi", "senses": [{"glosses": ["what"]}]},
            {"word": "muoto", "lang_code": "fi", "senses": [{"glosses": ["form"]}], "forms": [{"form": "muotoa", "source": "declension"}]},
            {"word": "muutos", "lang_code": "fi", "senses": [{"glosses": ["change"]}], "forms": [{"form": "muotoa", "source": "declension"}]},
        ]
        self.kaikki.write_text("".join(json.dumps(item) + "\n" for item in entries), encoding="utf-8")

        report = generate_learning_set_suggestions(self.root, "chapter")

        self.assertEqual([(item.lemma, item.glosses) for item in report.direct_suggestions], [("uusi", ("new",))])
        self.assertEqual(
            [(item.surface, item.lemma, item.known_lemma) for item in report.form_replacements],
            [("talossa", "talo", True), ("vanhaa", "vanha", False)],
        )
        self.assertEqual(
            [(item.surface, item.reason) for item in report.manual_reviews],
            [
                ("mita", "likely spelling or diacritic variant of 'mitä'; review and correct the learning set"),
                ("ei mitään", "multi-word expression; add or translate it deliberately"),
                ("muotoa", "matches multiple Kaikki base words; choose the intended word manually"),
                ("unknown", "no usable Kaikki meaning match"),
            ],
        )
        self.assertIn("## Use a base word instead", render_learning_set_suggestions(report))
        self.assertEqual(render_learning_set_dictionary_lines(report), "uusi - new\nvanha - old\n")

    def test_learning_set_suggestions_require_a_known_unique_id(self) -> None:
        with self.assertRaisesRegex(ValueError, "unknown learning set 'missing'"):
            generate_learning_set_suggestions(self.root, "missing")

