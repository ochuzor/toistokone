from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import backend.kaikki_meaning_suggestions as suggestion_module
from backend.kaikki_meaning_suggestions import _clean_gloss, _passage_output_stem, _word_list_output_stem, generate_learning_set_suggestions, generate_passage_suggestions, generate_suggestions, generate_word_list_suggestions, render_dictionary_lines, render_learning_set_dictionary_lines, render_learning_set_suggestions, render_passage_suggestions, render_suggestions, render_word_list_suggestions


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
        self.assertIn("Kaikki meaning cache: complete", progress)

    def test_reuses_the_cache_without_rescanning_kaikki(self) -> None:
        generate_suggestions(self.frequency, self.dictionary, self.kaikki, limit=1)

        progress: list[str] = []
        with patch("backend.kaikki_meaning_suggestions._populate_meaning_cache") as populate:
            suggestions = generate_suggestions(self.frequency, self.dictionary, self.kaikki, limit=1, progress=progress.append)

        populate.assert_not_called()
        self.assertEqual([(item.lemma, item.glosses) for item in suggestions], [("uusi", ("new", "fresh"))])
        self.assertIn("Kaikki meaning cache: reusing existing index", progress)

    def test_resolves_a_new_base_word_from_the_cache_without_rescanning(self) -> None:
        self.kaikki.write_text(
            self.kaikki.read_text(encoding="utf-8") + json.dumps({"word": "talo", "lang_code": "fi", "senses": [{"glosses": ["house"]}]}) + "\n",
            encoding="utf-8",
        )
        generate_suggestions(self.frequency, self.dictionary, self.kaikki, limit=1)
        word_list = self.root / "new-words.txt"
        word_list.write_text("talo\n", encoding="utf-8")

        with patch("backend.kaikki_meaning_suggestions._populate_meaning_cache") as populate:
            report = generate_word_list_suggestions(self.root, word_list)

        populate.assert_not_called()
        self.assertEqual([(item.surface, item.lemma) for item in report.resolutions], [("talo", "talo")])

    def test_rebuilds_the_cache_when_the_kaikki_source_changes(self) -> None:
        generate_suggestions(self.frequency, self.dictionary, self.kaikki, limit=1)
        self.kaikki.write_text(self.kaikki.read_text(encoding="utf-8") + json.dumps({"word": "extra", "lang_code": "fi", "senses": [{"glosses": ["extra"]}]}) + "\n", encoding="utf-8")

        with patch("backend.kaikki_meaning_suggestions._populate_meaning_cache", wraps=suggestion_module._populate_meaning_cache) as populate:
            generate_suggestions(self.frequency, self.dictionary, self.kaikki, limit=1)

        populate.assert_called_once()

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

    def test_passage_suggestions_resolve_forms_and_group_base_words(self) -> None:
        (self.root / "passages" / "oma-suomi").mkdir(parents=True)
        passage = self.root / "passages" / "oma-suomi" / "chapter.md"
        passage.write_text(
            "---\nid: chapter\n---\n\n# Otsikko\n\n## Alaotsikko\n\nOnko uusi talossa? Uusi.\n",
            encoding="utf-8",
        )
        self.dictionary.write_text("olla - to be\ntalo - house\n", encoding="utf-8")
        entries = [
            {"word": "olla", "lang_code": "fi", "senses": [{"glosses": ["to be"]}], "forms": [{"form": "on", "source": "conjugation"}]},
            {"word": "talo", "lang_code": "fi", "senses": [{"glosses": ["house"]}], "forms": [{"form": "talossa", "source": "declension"}]},
            {"word": "uusi", "lang_code": "fi", "senses": [{"glosses": ["new", "fresh"]}]},
        ]
        self.kaikki.write_text("".join(json.dumps(item) + "\n" for item in entries), encoding="utf-8")

        report = generate_passage_suggestions(self.root, Path("passages/oma-suomi/chapter.md"))

        self.assertEqual(report.source, Path("passages/oma-suomi/chapter.md"))
        self.assertEqual(
            [(item.surface, item.lemma, item.known_lemma) for item in report.resolutions],
            [("onko", "olla", True), ("uusi", "uusi", False), ("talossa", "talo", True)],
        )
        self.assertEqual(report.manual_reviews, ())
        self.assertEqual(render_passage_suggestions(report), """# Source: passages/oma-suomi/chapter.md

# Already in dictionary

olla - to be
talo - house

# Suggested additions — review before copying

uusi - new / fresh
""")
        self.assertEqual(_passage_output_stem(report.source), "passage-vocabulary-oma-suomi-chapter")

    def test_passage_suggestions_keep_ambiguous_dictionary_headwords_out_of_manual_review(self) -> None:
        (self.root / "passages").mkdir()
        passage = self.root / "passages" / "chapter.md"
        passage.write_text("---\nid: chapter\n---\n\n# Otsikko\n\nMutta.\n", encoding="utf-8")
        self.dictionary.write_text("mutta - but\n", encoding="utf-8")
        entries = [
            {"word": "mutta", "lang_code": "fi", "senses": [{"glosses": ["but"]}], "forms": [{"form": "mutta", "source": "inflection"}]},
            {"word": "mutto", "lang_code": "fi", "senses": [{"glosses": ["move"]}], "forms": [{"form": "mutta", "source": "inflection"}]},
        ]
        self.kaikki.write_text("".join(json.dumps(item) + "\n" for item in entries), encoding="utf-8")

        report = generate_passage_suggestions(self.root, Path("passages/chapter.md"))

        self.assertEqual([(item.surface, item.lemma, item.known_lemma) for item in report.resolutions], [("mutta", "mutta", True)])
        self.assertEqual(report.manual_reviews, ())

    def test_passage_suggestions_use_the_only_known_lemma_to_resolve_ambiguous_forms(self) -> None:
        (self.root / "passages").mkdir()
        passage = self.root / "passages" / "chapter.md"
        passage.write_text("---\nid: chapter\n---\n\nKissaa.\n", encoding="utf-8")
        self.dictionary.write_text("kissa - cat\n", encoding="utf-8")
        entries = [
            {"word": "kissa", "lang_code": "fi", "senses": [{"glosses": ["cat"]}], "forms": [{"form": "kissaa", "source": "declension"}]},
            {"word": "kissas", "lang_code": "fi", "senses": [{"glosses": ["your cat"]}], "forms": [{"form": "kissaa", "source": "declension"}]},
        ]
        self.kaikki.write_text("".join(json.dumps(item) + "\n" for item in entries), encoding="utf-8")

        report = generate_passage_suggestions(self.root, Path("passages/chapter.md"))

        self.assertEqual([(item.surface, item.lemma, item.known_lemma) for item in report.resolutions], [("kissaa", "kissa", True)])
        self.assertEqual(report.manual_reviews, ())

    def test_passage_suggestions_require_a_markdown_file_inside_passages(self) -> None:
        outside = self.root / "outside.md"
        outside.write_text("---\nid: outside\n---\n\n# Outside\n\nTalo.\n", encoding="utf-8")

        with self.assertRaisesRegex(ValueError, "inside"):
            generate_passage_suggestions(self.root, outside)

    def test_word_list_suggestions_resolve_forms_and_report_invalid_or_ambiguous_input(self) -> None:
        word_list = self.root / "new-words.txt"
        word_list.write_text("# Chapter words\ntalossa\nuusi\nolla\nuusi\ntwo words\nunknown\n", encoding="utf-8")
        self.dictionary.write_text("talo - house\nolla - to be\n", encoding="utf-8")
        entries = [
            {"word": "talo", "lang_code": "fi", "senses": [{"glosses": ["house"]}], "forms": [{"form": "talossa", "source": "declension"}]},
            {"word": "uusi", "lang_code": "fi", "senses": [{"glosses": ["new"]}]},
            {"word": "olla", "lang_code": "fi", "senses": [{"glosses": ["to be"]}]},
            {"word": "muoto", "lang_code": "fi", "senses": [{"glosses": ["form"]}], "forms": [{"form": "unknown", "source": "declension"}]},
            {"word": "muutos", "lang_code": "fi", "senses": [{"glosses": ["change"]}], "forms": [{"form": "unknown", "source": "declension"}]},
        ]
        self.kaikki.write_text("".join(json.dumps(item) + "\n" for item in entries), encoding="utf-8")

        report = generate_word_list_suggestions(self.root, Path("new-words.txt"))

        self.assertEqual(report.source, Path("new-words.txt"))
        self.assertEqual(
            [(item.surface, item.lemma, item.known_lemma) for item in report.resolutions],
            [("talossa", "talo", True), ("uusi", "uusi", False), ("olla", "olla", True)],
        )
        self.assertEqual(
            [(item.surface, item.reason) for item in report.manual_reviews],
            [
                ("line 6: two words", "expected one Finnish word per line"),
                ("unknown", "matches multiple Kaikki base words; choose the intended word manually"),
            ],
        )
        rendered = render_word_list_suggestions(report)
        self.assertIn("talo - house", rendered)
        self.assertIn("uusi - new", rendered)
        self.assertIn("line 6: two words", rendered)
        self.assertEqual(_word_list_output_stem(report.source), "word-list-vocabulary-new-words")

    def test_word_list_suggestions_require_an_existing_file(self) -> None:
        with self.assertRaisesRegex(ValueError, "existing file"):
            generate_word_list_suggestions(self.root, Path("missing.txt"))

