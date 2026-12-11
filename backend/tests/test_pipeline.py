from __future__ import annotations

import json
import io
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.app.content_health import get_content_health
from backend.pipeline import ImportReport, ImportValidationError, main, run_import
from backend.tests.kaikki_fixture import write_kaikki
from backend.sqlite import open_connection


class PipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        (self.root / "sentences").mkdir()
        (self.root / "frequency").mkdir()
        (self.root / "frequency" / "fi_50k.txt").write_text("talo 100\nruoka 90\nauto 80\ntehdä 70\n", encoding="utf-8")
        write_kaikki(self.root)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def write_sources(self, dictionary: str, sentences: dict[str, str] | None = None) -> None:
        (self.root / "dictionary.txt").write_text(dictionary, encoding="utf-8")
        for name, contents in (sentences or {}).items():
            (self.root / "sentences" / name).write_text(contents, encoding="utf-8")

    def test_import_generates_labelled_nominal_and_verb_forms(self) -> None:
        self.write_sources("talo - house\ntehdä - to do\nhyvä - good\nparticle - just\n", {"lesson.txt": "Talo on suuri. - The house is big.\n"})
        report = run_import(self.root)
        self.assertTrue(report.kaikki_index_rebuilt)
        self.assertTrue(report.recommendation_lemma_index_rebuilt)
        self.assertEqual(report.form_count, 52)
        self.assertEqual(report.missing_lexicon_profiles, ["particle"])
        with open_connection(self.root / "data" / "content.sqlite") as database:
            talo = database.execute("SELECT card_key, form, profile, prompt_label FROM word_forms JOIN vocabulary ON vocabulary.id = vocabulary_id WHERE finnish = 'talo' ORDER BY card_key").fetchall()
            verb = database.execute("SELECT card_key, form, prompt_label FROM word_forms JOIN vocabulary ON vocabulary.id = vocabulary_id WHERE finnish = 'tehdä' ORDER BY card_key").fetchall()
            adjective = database.execute("SELECT card_key, form, profile, prompt_label FROM word_forms JOIN vocabulary ON vocabulary.id = vocabulary_id WHERE finnish = 'hyvä' ORDER BY card_key").fetchall()
        self.assertIn(("nominal:inessive", "talossa", "nominal", "Inessiivi (missä?)"), talo)
        self.assertIn(("nominal:adessive", "talolla", "nominal", "Adessiivi (millä?)"), talo)
        self.assertIn(("nominal:ablative", "talolta", "nominal", "Ablatiivi (miltä?)"), talo)
        self.assertIn(("nominal:allative", "talolle", "nominal", "Allatiivi (mille?)"), talo)
        self.assertIn(("nominal:essive", "talona", "nominal", "Essiivi (minä?)"), talo)
        self.assertIn(("nominal:translative", "taloksi", "nominal", "Translatiivi (miksi?)"), talo)
        self.assertIn(("nominal:inessive-plural", "taloissa", "nominal", "Inessiivi, monikko (missä?)"), talo)
        self.assertIn(("nominal:allative-plural", "taloille", "nominal", "Allatiivi, monikko (mille?)"), talo)
        self.assertNotIn(("nominal:nominative", "talo", "nominal", "Nominatiivi (mikä?)"), talo)
        self.assertIn(("nominal:nominative-plural", "talot", "nominal", "Nominatiivi, monikko (mitkä?)"), talo)
        self.assertIn(("verb:present-3sg", "tekee", "hän ____"), verb)
        self.assertIn(("verb:past-3sg", "teki", "hän ____"), verb)
        self.assertIn(("verb:conditional-3sg", "tekisi", "hän ____"), verb)
        self.assertIn(("verb:present-passive", "tehdään", "passiivi ____"), verb)
        self.assertIn(("verb:negative-present-1sg", "en tee", "minä ____"), verb)
        self.assertIn(("verb:negative-present-3pl", "eivät tee", "he ____"), verb)
        self.assertIn(("verb:negative-past-1sg", "en tehnyt", "minä ____"), verb)
        self.assertIn(("verb:negative-past-3pl", "eivät tehneet", "he ____"), verb)
        self.assertEqual(len([card for card in verb if card[0].startswith("verb:past-")]), 6)
        self.assertEqual(len([card for card in verb if card[0].startswith("verb:conditional-")]), 6)
        self.assertFalse(any(card[1] in {"en tekisi", "olisin tehnyt", "tehtäisiin"} for card in verb))
        self.assertFalse(any(card[1] == "tehtiin" for card in verb))
        self.assertIn(("adjective:comparative", "parempi", "adjective-comparison", "Comparative"), adjective)
        self.assertIn(("adjective:superlative", "paras", "adjective-comparison", "Superlative"), adjective)
        second = run_import(self.root, dry_run=True)
        self.assertFalse(second.kaikki_index_rebuilt)
        self.assertFalse(second.recommendation_lemma_index_rebuilt)

    def test_negative_present_form_tracks_a_matching_sentence(self) -> None:
        self.write_sources("olla - to be\n", {"lesson.txt": "Eivät ole. - They are not.\n"})

        report = run_import(self.root)

        with open_connection(self.root / "data" / "content.sqlite") as database:
            forms = database.execute(
                """SELECT card_key, form FROM word_forms JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id
                   WHERE vocabulary.finnish = 'olla' ORDER BY card_key"""
            ).fetchall()
        self.assertIn(("verb:negative-present-3pl", "eivät ole"), forms)
        self.assertNotIn("Eivät ole.", [finding.finnish for finding in report.content_health.untracked_sentences])

    def test_ignores_legacy_passage_files(self) -> None:
        self.write_sources("talo - house\n")
        directory = self.root / "passages"
        directory.mkdir()
        (directory / "invalid.md").write_text("This legacy content is intentionally ignored.\n", encoding="utf-8")

        report = run_import(self.root)

        self.assertEqual(report.reading_text_file_count, 0)
        self.assertEqual(report.reading_text_count, 0)
        with open_connection(self.root / "data" / "content.sqlite") as database:
            self.assertEqual(database.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'passages'").fetchall(), [])

    def test_imports_generated_reading_text_with_ordered_paragraphs_and_tokens(self) -> None:
        words = ["talo", "ruoka", "auto", "hyvä", "tehdä", "olla", "one", "two", "three", "four"]
        self.write_sources("".join(f"{word} - meaning\n" for word in words))
        generated = self.root / "generated-reading-content" / "home"
        (generated / "learning-sets").mkdir(parents=True)
        (generated / "learning-paths").mkdir()
        (generated / "learning-sets" / "01.md").write_text("---\nid: reading-home-01\n---\n# Home\n\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8")
        (generated / "learning-paths" / "path.md").write_text("---\nid: reading-home\n---\n# Home\n\n- reading-home-01\n", encoding="utf-8")
        (generated / "reading-text.md").write_text("---\nid: reading-home\nlearning-path: reading-home\ndifficulty: 1\nsource: Example source\n---\n\n# Kotona\n\n## Aamulla\n\nTalo on suuri.\n\nAuto on pihalla.\n", encoding="utf-8")

        report = run_import(self.root)

        self.assertEqual(report.reading_text_file_count, 1)
        self.assertEqual(report.reading_text_count, 1)
        with open_connection(self.root / "data" / "content.sqlite") as database:
            self.assertEqual(database.execute("SELECT key, title, source FROM reading_texts").fetchall(), [("reading-home", "Kotona", "Example source")])
            self.assertEqual(database.execute("SELECT heading, finnish FROM reading_text_paragraphs WHERE reading_text_key = ? ORDER BY ordinal", ("reading-home",)).fetchall(), [("Aamulla", "Talo on suuri."), ("Aamulla", "Auto on pihalla.")])
            self.assertEqual({token for token, in database.execute("SELECT token_casefold FROM reading_text_tokens WHERE reading_text_key = ?", ("reading-home",))}, {"talo", "on", "suuri", "auto", "pihalla"})

    def test_imports_one_nested_sentence_directory_but_not_deeper(self) -> None:
        self.write_sources("talo - house\n", {"direct.txt": "Talo on suuri. - The house is big.\n"})
        nested = self.root / "sentences" / "oma-suomi"
        nested.mkdir()
        (nested / "chapter-one.txt").write_text("Talo on pieni. - The house is small.\n", encoding="utf-8")
        deeper = nested / "archive"
        deeper.mkdir()
        (deeper / "ignored.txt").write_text("Talo on vanha. - The house is old.\n", encoding="utf-8")
        progress: list[str] = []

        report = run_import(self.root, progress=progress.append)

        self.assertEqual(report.sentence_file_count, 2)
        self.assertEqual(report.sentence_count, 2)
        self.assertIn("Reading sentences (1/2): direct.txt", progress)
        self.assertIn("Reading sentences (2/2): oma-suomi/chapter-one.txt", progress)
        with open_connection(self.root / "data" / "content.sqlite") as database:
            self.assertEqual(
                database.execute("SELECT finnish FROM sentences ORDER BY finnish").fetchall(),
                [("Talo on pieni.",), ("Talo on suuri.",)],
            )

    def test_imports_sentence_notes_with_existing_parent_guide_and_sentence(self) -> None:
        self.write_sources("talo - house\n", {"lesson.txt": "Minkä talon näit? - Which house did you see?\n"})
        guides = self.root / "grammar-guides"
        guides.mkdir()
        (guides / "objects.md").write_text(
            "---\nid: finnish-objects\nkind: awareness\ntriggers: nominal:genitive\nsummary: Object forms.\n"
            "example: Näen talon. | I see the house.\nexample: Näen taloa. | I see the house.\n---\n\n# Objects\n",
            encoding="utf-8",
        )
        notes = self.root / "sentence-notes"
        notes.mkdir()
        (notes / "minka.md").write_text(
            "---\nid: minka-talon-nait\nsentence: Minkä talon näit?\nguide: finnish-objects\nsummary: A total object.\n---\n\n# Why minkä?\n\nIt asks which whole house.\n",
            encoding="utf-8",
        )

        report = run_import(self.root)

        self.assertEqual(report.sentence_note_file_count, 1)
        with open_connection(self.root / "data" / "content.sqlite") as database:
            self.assertEqual(database.execute(
                "SELECT sentence_notes.key, sentences.finnish, sentence_notes.guide_key, sentence_notes.title FROM sentence_notes JOIN sentences ON sentences.id = sentence_notes.sentence_id"
            ).fetchall(), [("minka-talon-nait", "Minkä talon näit?", "finnish-objects", "Why minkä?")])

    def test_imports_curated_kuka_and_keta_sentence_notes(self) -> None:
        self.write_sources("talo - house\n", {"lesson.txt": (
            "Ketä odotat? - Who are you waiting for?\n"
            "Kukaan ei ole kotona. - Nobody is home.\n"
            "Ketään ei ole kotona. - There is nobody at home.\n"
        )})
        guides = self.root / "grammar-guides"
        guides.mkdir()
        (guides / "objects.md").write_text(
            "---\nid: finnish-objects\nkind: awareness\ntriggers: nominal:genitive\nsummary: Object forms.\n"
            "example: Näen talon. | I see the house.\nexample: Näen taloa. | I see the house.\n---\n\n# Objects\n",
            encoding="utf-8",
        )
        notes = self.root / "sentence-notes"
        notes.mkdir()
        for key, sentence, summary in (
            ("keta-odotat", "Ketä odotat?", "Odottaa takes a partitive object."),
            ("kukaan-ei-ole-kotona", "Kukaan ei ole kotona.", "Kukaan is a nominative subject."),
            ("ketaan-ei-ole-kotona", "Ketään ei ole kotona.", "Ketään is a partitive existential subject."),
        ):
            (notes / f"{key}.md").write_text(
                f"---\nid: {key}\nsentence: {sentence}\nguide: finnish-objects\nsummary: {summary}\n---\n\n# Note\n\nExplanation.\n",
                encoding="utf-8",
            )

        report = run_import(self.root)

        self.assertEqual(report.sentence_note_file_count, 3)
        with open_connection(self.root / "data" / "content.sqlite") as database:
            self.assertEqual(database.execute(
                "SELECT key, sentence_id IS NOT NULL, guide_key FROM sentence_notes ORDER BY key"
            ).fetchall(), [
                ("keta-odotat", 1, "finnish-objects"),
                ("ketaan-ei-ole-kotona", 1, "finnish-objects"),
                ("kukaan-ei-ole-kotona", 1, "finnish-objects"),
            ])

    def test_sentence_note_requires_known_parent_guide_and_sentence(self) -> None:
        self.write_sources("talo - house\n", {"lesson.txt": "Talo on suuri. - The house is big.\n"})
        notes = self.root / "sentence-notes"
        notes.mkdir()
        (notes / "broken.md").write_text(
            "---\nid: missing-note\nsentence: Missing sentence.\nguide: unknown-guide\nsummary: Broken.\n---\n\n# Broken\n",
            encoding="utf-8",
        )

        with self.assertRaises(ImportValidationError) as caught:
            run_import(self.root)

        self.assertIn("source sentence 'Missing sentence.' was not found", caught.exception.report.fatal_errors[0])
        self.assertIn("unknown parent grammar guide 'unknown-guide'", caught.exception.report.fatal_errors[1])

    def test_imports_possessive_surfaces_for_a_sentence_guide(self) -> None:
        self.write_sources("talo - house\n", {"lesson.txt": "Taloni on pieni. - My house is small.\n"})
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "possessive.md").write_text(
            "---\nid: possessive-suffixes\nkind: awareness\nsentence: possessive\nsummary: Possession.\n"
            "example: Taloni on pieni. | My house is small.\nexample: Talonsa on uusi. | Their house is new.\n---\n\n# Possession\n",
            encoding="utf-8",
        )

        report = run_import(self.root)

        self.assertNotIn("Taloni on pieni.", [finding.finnish for finding in report.content_health.untracked_sentences])

        with open_connection(self.root / "data" / "content.sqlite") as database:
            surfaces = [surface for surface, in database.execute("SELECT surface FROM grammar_guide_possessive_surfaces WHERE guide_key = 'possessive-suffixes' ORDER BY surface")]
        self.assertEqual(surfaces, ["talomme", "taloni", "talonne", "talonsa", "talosi"])

    def test_partitive_and_elative_guides_import_the_curated_government_surfaces(self) -> None:
        self.write_sources("talo - house\n")
        guide_directory = self.root / "grammar-guides"
        guide_directory.mkdir()
        project_root = Path(__file__).resolve().parents[2]
        for name in ("nominal-elative.md", "partitive-verbs.md", "elative-verbs.md", "searching-elative-location.md"):
            (guide_directory / name).write_text((project_root / "grammar-guides" / name).read_text(encoding="utf-8"), encoding="utf-8")
        lexicon = self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl"
        forms = {
            "rakastaa": "rakastan", "odottaa": "odotan", "pelätä": "pelkään",
            "pitää": "pidän", "tykätä": "tykkään", "nauttia": "nautin",
            "puhua": "puhun", "kiinnostua": "kiinnostun", "etsiä": "etsin",
        }
        with lexicon.open("a", encoding="utf-8") as source:
            for lemma, surface in forms.items():
                source.write(json.dumps({
                    "word": lemma, "lang_code": "fi", "forms": [{
                        "form": surface, "source": "conjugation",
                        "tags": ["indicative", "present", "first-person", "singular"],
                    }],
                }) + "\n")

        run_import(self.root)

        with open_connection(self.root / "data" / "content.sqlite") as database:
            surfaces = {
                guide_key: {surface for surface, in database.execute(
                    "SELECT surface FROM grammar_guide_government_surfaces WHERE guide_key = ?", (guide_key,)
                )}
                for guide_key in ("partitive-verbs", "elative-verbs", "searching-elative-location")
            }
        self.assertEqual(surfaces["partitive-verbs"], {"rakastan", "odotan", "pelkään"})
        self.assertEqual(surfaces["elative-verbs"], {"pidän", "tykkään", "nautin", "puhun", "kiinnostun"})
        self.assertEqual(surfaces["searching-elative-location"], {"etsin"})

    def test_spoken_mappings_are_tracked_and_require_known_standard_surfaces(self) -> None:
        self.write_sources("olla - to be\n", {"lesson.txt": "Mä oon täällä. - I am here.\n"})
        (self.root / "puhekieli").mkdir()
        (self.root / "puhekieli" / "mappings.md").write_text(
            "# Puhekieli mappings\n\nRecognition-only mappings for reading breaks.\n\n| Kirjakieli | Puhekieli |\n| --- | --- |\n| olen | oon |\n",
            encoding="utf-8",
        )
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "spoken.md").write_text(
            "---\nid: puhekieli\nkind: awareness\nsentence: spoken\nsummary: Spoken Finnish.\n"
            "example: Mä oon täällä. | I am here.\nexample: Sä oot täällä. | You are here.\n---\n\n# Spoken Finnish\n",
            encoding="utf-8",
        )

        report = run_import(self.root)

        self.assertNotIn("Mä oon täällä.", [finding.finnish for finding in report.content_health.untracked_sentences])
        with open_connection(self.root / "data" / "content.sqlite") as database:
            self.assertEqual(database.execute(
                "SELECT surface, standard_surface FROM grammar_guide_spoken_surfaces WHERE guide_key = 'puhekieli'"
            ).fetchall(), [("oon", "olen")])

        (self.root / "puhekieli" / "mappings.md").write_text(
            "| Kirjakieli | Puhekieli |\n| --- | --- |\n| puuttuu | puhekieli |\n",
            encoding="utf-8",
        )
        with self.assertRaises(ImportValidationError) as raised:
            run_import(self.root, dry_run=True)
        self.assertTrue(any("kirjakieli surface 'puuttuu' is not a known vocabulary or form surface" in error for error in raised.exception.report.fatal_errors))

    def test_imports_a_learning_set_landmark(self) -> None:
        self.write_sources(
            "talo - house\nruoka - food\nauto - car\ntehdä - to do\nhyvä - good\n"
            "kieli - language\nkiitos - thanks\nnaimaton - single\nhe - they\nolla - to be\n"
        )
        (self.root / "learning-sets").mkdir()
        (self.root / "learning-sets" / "chapter-two.md").write_text(
            "---\nid: chapter-two\n---\n\n# Chapter two\n\n"
            "- talo\n- ruoka\n- auto\n- tehdä\n- hyvä\n- kieli\n- kiitos\n- naimaton\n- he\n- olla\n",
            encoding="utf-8",
        )
        (self.root / "learning-landmarks").mkdir()
        (self.root / "learning-landmarks" / "chapter-two.md").write_text(
            "---\nid: chapter-two-spoken-finnish\ntarget: set:chapter-two\nsummary: Spoken Finnish.\n"
            "example: Kiitti! | Thanks!\nexample: Me ollaan täällä. | We are here.\n---\n\n# Spoken Finnish\n\nDetails.\n",
            encoding="utf-8",
        )

        run_import(self.root)

        with open_connection(self.root / "data" / "content.sqlite") as database:
            landmark = database.execute(
                "SELECT key, target_type, target_key, title FROM learning_landmarks"
            ).fetchone()
        self.assertEqual(landmark, ("chapter-two-spoken-finnish", "set", "chapter-two", "Spoken Finnish"))

    def test_imperative_guide_tracks_all_dictionary_verb_commands(self) -> None:
        self.write_sources(
            "olla - to be\ntehdä - to do\n",
            {"lesson.txt": "Ole hiljaa. - Be quiet.\nOlkaa hiljaa. - Be quiet, everyone.\n"},
        )
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "imperative.md").write_text(
            "---\nid: imperative\nkind: awareness\nsentence: imperative\nsummary: Commands.\n"
            "example: Ole hiljaa. | Be quiet.\nexample: Olkaa hiljaa. | Be quiet, everyone.\n---\n\n# Commands\n",
            encoding="utf-8",
        )

        report = run_import(self.root)

        self.assertNotIn("Ole hiljaa.", [finding.finnish for finding in report.content_health.untracked_sentences])
        self.assertNotIn("Olkaa hiljaa.", [finding.finnish for finding in report.content_health.untracked_sentences])
        with open_connection(self.root / "data" / "content.sqlite") as database:
            surfaces = [
                surface
                for surface, in database.execute(
                    "SELECT surface FROM grammar_guide_imperative_surfaces WHERE guide_key = 'imperative' ORDER BY surface"
                )
            ]
        self.assertEqual(surfaces, ["ole", "olkaa", "tee", "tehkää"])

    def test_question_particle_guide_tracks_question_surface(self) -> None:
        self.write_sources("olla - to be\n", {"lesson.txt": "Onko talo suuri? - Is the house big?\n"})
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "question-particle.md").write_text(
            "---\nid: question-particle\nkind: awareness\ntriggers: verb:present-3sg\n"
            "summary: Questions.\nexample: Onko talo suuri? | Is the house big?\n"
            "example: Onko tämä hyvä? | Is this good?\n---\n\n# Questions\n",
            encoding="utf-8",
        )

        report = run_import(self.root)

        self.assertNotIn("Onko talo suuri?", [finding.finnish for finding in report.content_health.untracked_sentences])
        health = get_content_health(self.root / "data" / "content.sqlite")
        self.assertNotIn("Onko talo suuri?", [finding.finnish for finding in health.untracked_sentences])

    def test_sentence_surface_guide_persists_only_curated_tokens(self) -> None:
        self.write_sources("talo - house\n", {"lesson.txt": "Talo on vieläkin suuri. - The house is still big.\nJokin on talossa. - Something is in the house.\n"})
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "emphasis.md").write_text(
            "---\nid: emphasis-particle-kin\nkind: awareness\nsentence: surfaces\n"
            "surfaces: vieläkin, minäkin\nsummary: Notice -kin.\n"
            "example: Talo on vieläkin suuri. | The house is still big.\n"
            "example: Minäkin opiskelen suomea. | I study Finnish too.\n---\n\n# Emphasis particle\n",
            encoding="utf-8",
        )

        run_import(self.root)

        with open_connection(self.root / "data" / "content.sqlite") as database:
            surfaces = database.execute(
                "SELECT surface FROM grammar_guide_sentence_surfaces WHERE guide_key = ? ORDER BY surface",
                ("emphasis-particle-kin",),
            ).fetchall()
        self.assertEqual(surfaces, [("minäkin",), ("vieläkin",)])

    def test_negative_context_guides_import_verified_multiword_surfaces_and_prerequisites(self) -> None:
        self.write_sources(
            "tehdä - to do\n",
            {"lesson.txt": "En tekisi sitä. - I would not do that.\nEi tehdä sitä. - It is not done.\nÄlä tee sitä. - Do not do that.\n"},
        )
        directory = self.root / "grammar-guides"
        directory.mkdir()
        guide_sources = {
            "conditional.md": "---\nid: verb-conditional\nkind: awareness\ntriggers: verb:conditional-1sg\nsummary: Conditional.\nexample: Tekisin sen. | I would do it.\nexample: Tekisit sen. | You would do it.\n---\n\n# Conditional\n",
            "passive.md": "---\nid: verb-present-passive\nform: verb:present-passive\nsummary: Passive.\nexample: Tehdään ruokaa. | Let's make food.\nexample: Ruokaa tehdään. | Food is made.\n---\n\n# Passive\n",
            "imperative.md": "---\nid: imperative\nkind: awareness\nsentence: imperative\nsummary: Commands.\nexample: Tee se. | Do it.\nexample: Tehkää se. | Do it, everyone.\n---\n\n# Commands\n",
            "negative-conditional.md": "---\nid: negative-conditional\nkind: awareness\nsentence: negative-conditional\nrequires: verb-conditional\nsummary: Negative conditional.\nexample: En tekisi sitä. | I would not do that.\nexample: Et tekisi sitä. | You would not do that.\n---\n\n# Negative conditional\n",
            "negative-passive.md": "---\nid: negative-passive\nkind: awareness\nsentence: negative-passive\nrequires: verb-present-passive\nsummary: Negative passive.\nexample: Ei tehdä sitä. | It is not done.\nexample: Ei puhuta nyt. | We are not speaking now.\n---\n\n# Negative passive\n",
            "negative-imperative.md": "---\nid: negative-imperative\nkind: awareness\nsentence: negative-imperative\nrequires: imperative\nsummary: Negative command.\nexample: Älä tee sitä. | Do not do that.\nexample: Älkää tehkö sitä. | Do not do that, everyone.\n---\n\n# Negative command\n",
        }
        for name, source in guide_sources.items():
            (directory / name).write_text(source, encoding="utf-8")

        try:
            report = run_import(self.root)
        except ImportValidationError as error:
            self.fail("\n".join(error.report.fatal_errors))

        self.assertNotIn("En tekisi sitä.", [finding.finnish for finding in report.content_health.untracked_sentences])
        self.assertNotIn("Ei tehdä sitä.", [finding.finnish for finding in report.content_health.untracked_sentences])
        self.assertNotIn("Älä tee sitä.", [finding.finnish for finding in report.content_health.untracked_sentences])
        with open_connection(self.root / "data" / "content.sqlite") as database:
            self.assertEqual(
                database.execute(
                    "SELECT prerequisite_guide_key FROM grammar_guide_prerequisites WHERE guide_key = 'negative-conditional'"
                ).fetchall(),
                [("verb-conditional",)],
            )
            self.assertEqual(
                database.execute(
                    "SELECT surface FROM grammar_guide_sentence_surfaces WHERE guide_key = 'negative-imperative'"
                ).fetchall(),
                [("älkää tehkö",), ("älä tee",)],
            )


    def test_normal_import_assigns_a_new_content_revision(self) -> None:
        self.write_sources("talo - house\n")
        run_import(self.root)
        content_path = self.root / "data" / "content.sqlite"
        with open_connection(content_path) as database:
            first_revision = database.execute(
                "SELECT value FROM content_metadata WHERE key = 'revision'"
            ).fetchone()[0]

        run_import(self.root)

        with open_connection(content_path) as database:
            second_revision = database.execute(
                "SELECT value FROM content_metadata WHERE key = 'revision'"
            ).fetchone()[0]
        self.assertNotEqual(first_revision, second_revision)

        run_import(self.root, dry_run=True)

        with open_connection(content_path) as database:
            self.assertEqual(
                database.execute(
                    "SELECT value FROM content_metadata WHERE key = 'revision'"
                ).fetchone()[0],
                second_revision,
            )

    def test_grammar_guides_are_imported_with_validated_metadata(self) -> None:
        self.write_sources("talo - house\n")
        directory = self.root / "grammar-guides"
        directory.mkdir()
        for form, title in (("genitive", "Genetiivi"), ("partitive", "Partitiivi"), ("inessive", "Inessiivi"), ("elative", "Elatiivi"), ("illative", "Illatiivi"), ("allative", "Allatiivi"), ("essive", "Essiivi"), ("translative", "Translatiivi"), ("inessive-plural", "Inessiivi, monikko"), ("elative-plural", "Elatiivi, monikko"), ("illative-plural", "Illatiivi, monikko"), ("adessive-plural", "Adessiivi, monikko"), ("ablative-plural", "Ablatiivi, monikko"), ("allative-plural", "Allatiivi, monikko")):
            (directory / f"{form}.md").write_text(
                f"---\nid: nominal-{form}\nform: nominal:{form}\nsummary: {title} summary.\n"
                "example: Kirja pöydälle. | A book onto the table.\n"
                "example: Anna se opettajalle. | Give it to the teacher.\n---\n\n"
                f"# {title}\n\n## More detail\n\nDetails.\n",
                encoding="utf-8",
            )
        (directory / "present-passive.md").write_text(
            "---\nid: verb-present-passive\nform: verb:present-passive\nsummary: Present passive summary.\n"
            "example: Tehdään ruokaa. | Let's make food.\n"
            "example: Suomessa puhutaan suomea. | Finnish is spoken in Finland.\n---\n\n"
            "# Present passive\n\n## More detail\n\nDetails.\n",
            encoding="utf-8",
        )
        report = run_import(self.root)
        self.assertEqual(report.grammar_guide_file_count, 15)
        with open_connection(self.root / "data" / "content.sqlite") as database:
            guides = database.execute(
                "SELECT grammar_guide_triggers.target_form, grammar_guides.title "
                "FROM grammar_guides JOIN grammar_guide_triggers ON grammar_guide_triggers.guide_key = grammar_guides.key "
                "ORDER BY grammar_guide_triggers.target_form"
            ).fetchall()
        self.assertEqual(guides, [
            ("nominal:ablative-plural", "Ablatiivi, monikko"),
            ("nominal:adessive-plural", "Adessiivi, monikko"),
            ("nominal:allative", "Allatiivi"),
            ("nominal:allative-plural", "Allatiivi, monikko"),
            ("nominal:elative", "Elatiivi"),
            ("nominal:elative-plural", "Elatiivi, monikko"),
            ("nominal:essive", "Essiivi"),
            ("nominal:genitive", "Genetiivi"),
            ("nominal:illative", "Illatiivi"),
            ("nominal:illative-plural", "Illatiivi, monikko"),
            ("nominal:inessive", "Inessiivi"),
            ("nominal:inessive-plural", "Inessiivi, monikko"),
            ("nominal:partitive", "Partitiivi"),
            ("nominal:translative", "Translatiivi"),
            ("verb:present-passive", "Present passive"),
        ])

    def test_awareness_guide_uses_multiple_supported_triggers(self) -> None:
        self.write_sources("talo - house\ntehdä - do\n")
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "question-particle.md").write_text(
            "---\nid: question-particle\nkind: awareness\n"
            "triggers: verb:present-1sg, verb:present-2sg, verb:present-3sg\n"
            "summary: Make a yes/no question.\n"
            "example: Haluatko kahvia? | Do you want coffee?\n"
            "example: Onko tämä hyvä? | Is this good?\n---\n\n# Question particle\n\nDetails.\n",
            encoding="utf-8",
        )
        run_import(self.root)
        with open_connection(self.root / "data" / "content.sqlite") as database:
            self.assertEqual(database.execute("SELECT kind FROM grammar_guides WHERE key = 'question-particle'").fetchone()[0], "awareness")
            self.assertEqual([row[0] for row in database.execute(
                "SELECT target_form FROM grammar_guide_triggers WHERE guide_key = 'question-particle' ORDER BY ordinal"
            )], ["verb:present-1sg", "verb:present-2sg", "verb:present-3sg"])

    def test_word_targeted_awareness_guide_validates_and_persists_its_dictionary_words(self) -> None:
        self.write_sources("talo - house\nruoka - food\n")
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "time.md").write_text(
            "---\nid: talo-time\nkind: awareness\ntriggers: nominal:essive, nominal:inessive\nwords: talo\n"
            "summary: A word-specific guide.\nexample: Talona se toimii. | It works as a house.\n"
            "example: Talossa asun. | I live in the house.\n---\n\n# Talo guide\n",
            encoding="utf-8",
        )

        run_import(self.root)

        with open_connection(self.root / "data" / "content.sqlite") as database:
            self.assertEqual(database.execute(
                "SELECT vocabulary.finnish FROM grammar_guide_words JOIN vocabulary ON vocabulary.id = grammar_guide_words.vocabulary_id WHERE guide_key = 'talo-time'"
            ).fetchall(), [("talo",)])

        (directory / "time.md").write_text(
            "---\nid: talo-time\nkind: awareness\ntriggers: nominal:essive\nwords: missing, missing\n"
            "summary: A word-specific guide.\nexample: Talo. | A house.\nexample: Talossa. | In a house.\n---\n\n# Talo guide\n",
            encoding="utf-8",
        )
        with self.assertRaises(ImportValidationError) as raised:
            run_import(self.root, dry_run=True)
        self.assertTrue(any("grammar-guide words must be unique" in error for error in raised.exception.report.fatal_errors))
        self.assertTrue(any("grammar-guide word 'missing' is not in dictionary.txt" in error for error in raised.exception.report.fatal_errors))

    def test_object_awareness_guide_accepts_existing_object_form_triggers(self) -> None:
        self.write_sources("talo - house\n")
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "finnish-objects.md").write_text(
            "---\nid: finnish-objects\nkind: awareness\n"
            "triggers: nominal:genitive, nominal:partitive, nominal:nominative-plural, nominal:partitive-plural, nominal:accusative, nominal-plural:partitive, nominal-plural:accusative\n"
            "summary: Finnish object forms.\n"
            "example: Luen kirjan. | I read the book.\n"
            "example: Luen kirjaa. | I am reading the book.\n---\n\n# Finnish objects\n",
            encoding="utf-8",
        )

        run_import(self.root)

        with open_connection(self.root / "data" / "content.sqlite") as database:
            triggers = [row[0] for row in database.execute(
                "SELECT target_form FROM grammar_guide_triggers WHERE guide_key = 'finnish-objects' ORDER BY ordinal"
            )]
        self.assertEqual(triggers, [
            "nominal:genitive",
            "nominal:partitive",
            "nominal:nominative-plural",
            "nominal:partitive-plural",
            "nominal:accusative",
            "nominal-plural:partitive",
            "nominal-plural:accusative",
        ])

    def test_invalid_grammar_guide_stops_before_import(self) -> None:
        self.write_sources("talo - house\n")
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "bad.md").write_text("---\nid: bad\nform: nominal:abessive\nsummary: Missing examples.\n---\n# Bad\n", encoding="utf-8")
        with self.assertRaises(ImportValidationError) as raised:
            run_import(self.root)
        self.assertTrue(any("unsupported grammar-guide form 'nominal:abessive'" in error for error in raised.exception.report.fatal_errors))

    def test_grammar_guide_rejects_unknown_prerequisite(self) -> None:
        self.write_sources("tehdä - to do\n")
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "bad.md").write_text(
            "---\nid: negative-conditional\nkind: awareness\nsentence: negative-conditional\nrequires: missing-guide\nsummary: Negative conditional.\n"
            "example: En tekisi sitä. | I would not do that.\nexample: Et tekisi sitä. | You would not do that.\n---\n\n# Negative conditional\n",
            encoding="utf-8",
        )

        with self.assertRaises(ImportValidationError) as raised:
            run_import(self.root)

        self.assertTrue(any("requires unknown guide 'missing-guide'" in error for error in raised.exception.report.fatal_errors))

    def test_learning_sets_import_membership_and_report_coverage(self) -> None:
        words = ["talo", "tehdä", *[f"word-{number}" for number in range(1, 9)]]
        self.write_sources("".join(f"{word} - meaning\n" for word in words), {"lesson.txt": "Talossa asun. - I live in the house.\n"})
        directory = self.root / "learning-sets"
        directory.mkdir()
        (directory / "renamed-file.md").write_text("---\nid: home-life\n---\n\n# Home life\n\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8")

        report = run_import(self.root)

        self.assertEqual(report.learning_set_file_count, 1)
        self.assertEqual(report.learning_set_coverage[0].title, "Home life")
        self.assertEqual(report.learning_set_coverage[0].word_count, 10)
        self.assertIn("## Learning-set coverage\n- Home life: 10 words", report.render(dry_run=False))
        with open_connection(self.root / "data" / "content.sqlite") as database:
            membership = database.execute(
                "SELECT learning_sets.key, learning_sets.title, vocabulary.finnish "
                "FROM learning_sets JOIN learning_set_words ON learning_set_words.set_key = learning_sets.key "
                "JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id ORDER BY vocabulary.finnish"
            ).fetchall()
        self.assertEqual(len(membership), 10)
        self.assertIn(("home-life", "Home life", "talo"), membership)
        self.assertIn(("home-life", "Home life", "tehdä"), membership)

    def test_learning_set_unknown_or_duplicate_words_fail_import(self) -> None:
        self.write_sources("talo - house\n")
        directory = self.root / "learning-sets"
        directory.mkdir()
        (directory / "invalid.md").write_text("---\nid: invalid\n---\n# Invalid\n- talo\n- talo\n- puuttuu\n", encoding="utf-8")

        with self.assertRaises(ImportValidationError) as raised:
            run_import(self.root)

        errors = raised.exception.report.fatal_errors
        self.assertTrue(any("duplicate learning-set word 'talo'" in error for error in errors))
        self.assertTrue(any("unknown dictionary word 'puuttuu'" in error for error in errors))
        self.assertTrue(any("at least 10 dictionary words" in error for error in errors))

    def test_learning_set_ids_are_required_valid_and_unique(self) -> None:
        words = ["talo", *[f"word-{number}" for number in range(1, 10)]]
        self.write_sources("".join(f"{word} - meaning\n" for word in words))
        directory = self.root / "learning-sets"
        directory.mkdir()
        entries = "".join(f"- {word}\n" for word in words)
        (directory / "missing.md").write_text("# Missing ID\n" + entries, encoding="utf-8")
        (directory / "malformed.md").write_text("---\nid: Not Valid\n---\n# Malformed\n" + entries, encoding="utf-8")
        (directory / "first.md").write_text("---\nid: duplicate\n---\n# First\n" + entries, encoding="utf-8")
        (directory / "second.md").write_text("---\nid: duplicate\n---\n# Second\n" + entries, encoding="utf-8")

        with self.assertRaises(ImportValidationError) as raised:
            run_import(self.root)

        errors = raised.exception.report.fatal_errors
        self.assertTrue(any("expected opening '---'" in error for error in errors))
        self.assertTrue(any("must use lower-case kebab-case" in error for error in errors))
        self.assertTrue(any("conflicts with" in error and "first.md" in error for error in errors))

    def test_changed_kaikki_source_rebuilds_the_index(self) -> None:
        self.write_sources("talo - house\n")
        run_import(self.root)
        path = self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl"
        with path.open("a", encoding="utf-8") as source:
            source.write("\n")
        report = run_import(self.root, dry_run=True)
        self.assertTrue(report.kaikki_index_rebuilt)
        self.assertTrue(report.kaikki_locator_rebuilt)

    def test_added_dictionary_word_reuses_locator_without_a_full_source_scan(self) -> None:
        self.write_sources("talo - house\n")
        first = run_import(self.root, dry_run=True)
        self.assertTrue(first.kaikki_locator_rebuilt)

        self.write_sources("talo - house\nauto - car\n")
        progress: list[str] = []
        report = run_import(self.root, dry_run=True, progress=progress.append)

        self.assertTrue(report.kaikki_index_rebuilt)
        self.assertFalse(report.kaikki_locator_rebuilt)
        self.assertIn("Kaikki entry locator: reusing existing locator", progress)
        self.assertIn("Kaikki form index: adding 1 requested entries", progress)
        self.assertNotIn("Kaikki form index: scanning unresolved entries", progress)
        with open_connection(self.root / "data" / "kaikki-forms.sqlite") as database:
            forms = database.execute("SELECT form FROM candidates WHERE lemma = 'auto'").fetchall()
        self.assertIn(("autossa",), forms)

    def test_unresolved_locator_word_uses_the_existing_full_scan_fallback(self) -> None:
        self.write_sources("unknown - unknown\n")
        progress: list[str] = []

        report = run_import(self.root, dry_run=True, progress=progress.append)

        self.assertEqual(report.missing_lexicon_profiles, ["unknown"])
        self.assertIn("Kaikki form index: scanning unresolved entries", progress)

    def test_progress_reports_import_phases_and_cached_indexes(self) -> None:
        self.write_sources("talo - house\n", {"lesson.txt": "Talo on suuri. - The house is big.\n"})
        first_progress: list[str] = []

        run_import(self.root, dry_run=True, progress=first_progress.append)

        self.assertIn("Reading dictionary", first_progress)
        self.assertIn("Reading learning paths", first_progress)
        self.assertIn("Kaikki entry locator: building", first_progress)
        self.assertIn("Kaikki form index: rebuilding", first_progress)
        self.assertIn("Kaikki form index: complete", first_progress)
        self.assertIn("Reading sentences (1/1): lesson.txt", first_progress)
        self.assertIn("Recommendation lemma index: rebuilding", first_progress)
        self.assertIn("Analyzing content health", first_progress)
        self.assertIn("Dry run: skipping content database build", first_progress)
        self.assertEqual(first_progress[-1], "Writing import report")

        cached_progress: list[str] = []
        run_import(self.root, dry_run=True, progress=cached_progress.append)

        self.assertIn("Kaikki form index: reusing existing index", cached_progress)
        self.assertIn("Kaikki entry locator: reusing existing locator", cached_progress)
        self.assertIn("Recommendation lemma index: reusing existing index", cached_progress)

    def test_report_uses_canonical_form_and_lists_alternatives(self) -> None:
        path = self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl"
        with path.open("a", encoding="utf-8") as source:
            source.write(json.dumps({"word": "talo", "lang_code": "fi", "forms": [{"form": "talojen", "source": "declension", "tags": ["genitive", "singular"]}]}) + "\n")
        self.write_sources("talo - house\n")
        report = run_import(self.root)
        self.assertEqual(report.form_alternatives["talo"]["nominal:genitive"], ["talojen"])

    def test_capitalized_identical_entries_are_forms_only(self) -> None:
        path = self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl"
        with path.open("a", encoding="utf-8") as source:
            source.write(json.dumps({
                "word": "Helsinki", "lang_code": "fi", "pos": "name",
                "forms": [
                    {"form": "Helsinki", "source": "declension", "tags": ["nominative", "singular"]},
                    {"form": "Helsingin", "source": "declension", "tags": ["genitive", "singular"]},
                    {"form": "Helsingissä", "source": "declension", "tags": ["inessive", "singular"]},
                ],
            }) + "\n")
            source.write(json.dumps({
                "word": "Talo", "lang_code": "fi", "pos": "name",
                "forms": [{"form": "Talon-nimi", "source": "declension", "tags": ["genitive", "singular"]}],
            }) + "\n")
        self.write_sources("Helsinki - Helsinki\nsauna - sauna\nItävalta - Austria\ntalo - house\n")

        run_import(self.root)

        with open_connection(self.root / "data" / "content.sqlite") as database:
            flags = database.execute(
                "SELECT finnish, meaning_quizzable FROM vocabulary ORDER BY finnish"
            ).fetchall()
            helsinki_forms = database.execute(
                "SELECT card_key, form FROM word_forms JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id WHERE vocabulary.finnish = 'Helsinki' ORDER BY card_key"
            ).fetchall()
            talo_forms = database.execute(
                "SELECT form FROM word_forms JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id WHERE vocabulary.finnish = 'talo'"
            ).fetchall()
        self.assertEqual(flags, [("Helsinki", 0), ("Itävalta", 1), ("sauna", 1), ("talo", 1)])
        self.assertIn(("nominal:inessive", "Helsingissä"), helsinki_forms)
        self.assertNotIn(("Talon-nimi",), talo_forms)

    def test_pronoun_forms_are_assigned_to_their_singular_or_plural_lemma(self) -> None:
        path = self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl"
        pronoun_entry = {
            "word": "ne",
            "lang_code": "fi",
            "inflection_templates": [{"name": "fi-decl-pron/se"}],
            "forms": [
                {"form": "se", "source": "inflection", "tags": ["nominative", "singular"]},
                {"form": "sen", "source": "inflection", "tags": ["genitive", "singular"]},
                {"form": "sitä", "source": "inflection", "tags": ["partitive", "singular"]},
                {"form": "se", "source": "inflection", "tags": ["accusative", "singular"]},
                {"form": "siinä", "source": "inflection", "tags": ["inessive", "singular"]},
                {"form": "siitä", "source": "inflection", "tags": ["elative", "singular"]},
                {"form": "siihen", "source": "inflection", "tags": ["illative", "singular"]},
                {"form": "sillä", "source": "inflection", "tags": ["adessive", "singular"]},
                {"form": "siltä", "source": "inflection", "tags": ["ablative", "singular"]},
                {"form": "sille", "source": "inflection", "tags": ["allative", "singular"]},
                {"form": "ne", "source": "inflection", "tags": ["nominative", "plural"]},
                {"form": "niiden", "source": "inflection", "tags": ["genitive", "plural"]},
                {"form": "niitä", "source": "inflection", "tags": ["partitive", "plural"]},
                {"form": "ne", "source": "inflection", "tags": ["accusative", "plural"]},
                {"form": "niissä", "source": "inflection", "tags": ["inessive", "plural"]},
                {"form": "niistä", "source": "inflection", "tags": ["elative", "plural"]},
                {"form": "niihin", "source": "inflection", "tags": ["illative", "plural"]},
                {"form": "niillä", "source": "inflection", "tags": ["adessive", "plural"]},
                {"form": "niiltä", "source": "inflection", "tags": ["ablative", "plural"]},
                {"form": "niille", "source": "inflection", "tags": ["allative", "plural"]},
            ],
        }
        with path.open("a", encoding="utf-8") as source:
            source.write(json.dumps(pronoun_entry) + "\n")
        self.write_sources("se - it\nne - they\n")

        report = run_import(self.root)

        self.assertEqual(report.missing_lexicon_profiles, [])
        with open_connection(self.root / "data" / "content.sqlite") as database:
            singular_forms = database.execute(
                "SELECT card_key, form FROM word_forms JOIN vocabulary ON vocabulary.id = vocabulary_id WHERE finnish = 'se' ORDER BY card_key"
            ).fetchall()
            plural_forms = database.execute(
                "SELECT card_key, form FROM word_forms JOIN vocabulary ON vocabulary.id = vocabulary_id WHERE finnish = 'ne' ORDER BY card_key"
            ).fetchall()
        self.assertIn(("nominal:partitive", "sitä"), singular_forms)
        self.assertIn(("nominal:inessive", "siinä"), singular_forms)
        self.assertIn(("nominal:adessive", "sillä"), singular_forms)
        self.assertNotIn(("nominal:nominative", "se"), singular_forms)
        self.assertNotIn(("nominal:accusative", "se"), singular_forms)
        self.assertNotIn(("nominal-plural:partitive", "niitä"), singular_forms)
        self.assertIn(("nominal-plural:partitive", "niitä"), plural_forms)
        self.assertIn(("nominal-plural:inessive", "niissä"), plural_forms)
        self.assertIn(("nominal-plural:adessive", "niillä"), plural_forms)
        self.assertNotIn(("nominal-plural:accusative", "ne"), plural_forms)
        self.assertNotIn(("nominal:partitive", "sitä"), plural_forms)
        self.assertFalse(any(card_key.startswith("nominal:") for card_key, _ in plural_forms))

    def test_personal_pronouns_receive_accusative_cards_only(self) -> None:
        path = self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl"
        entries = [
            ("minä", "me", "minut", "meidät"),
            ("sinä", "te", "sinut", "teidät"),
            ("hän", "he", "hänet", "heidät"),
        ]
        with path.open("a", encoding="utf-8") as source:
            source.write(json.dumps({
                "word": "talo",
                "lang_code": "fi",
                "forms": [{"form": "talon", "source": "declension", "tags": ["accusative", "genitive", "singular"]}],
            }) + "\n")
            for singular, plural, singular_accusative, plural_accusative in entries:
                source.write(json.dumps({
                    "word": plural,
                    "lang_code": "fi",
                    "pos": "pron",
                    "forms": [
                        {"form": singular, "source": "declension", "tags": ["nominative", "singular"]},
                        {"form": singular_accusative, "source": "declension", "tags": ["accusative", "singular"]},
                        {"form": f"{singular}n", "source": "declension", "tags": ["genitive", "singular"]},
                        {"form": plural, "source": "declension", "tags": ["nominative", "plural"]},
                        {"form": plural_accusative, "source": "declension", "tags": ["accusative", "plural"]},
                        {"form": f"{plural}n", "source": "declension", "tags": ["genitive", "plural"]},
                    ],
                }) + "\n")
        self.write_sources("minä - I\nsinä - you\nhän - he / she\nme - we\nte - you (pl)\nhe - they\ntalo - house\n")

        run_import(self.root)

        with open_connection(self.root / "data" / "content.sqlite") as database:
            accusatives = database.execute(
                "SELECT vocabulary.finnish, word_forms.card_key, word_forms.form, word_forms.prompt_label FROM word_forms JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id WHERE word_forms.card_key LIKE '%:accusative' ORDER BY vocabulary.finnish"
            ).fetchall()
        self.assertEqual(accusatives, [
            ("he", "nominal-plural:accusative", "heidät", "Akkusatiivi"),
            ("hän", "nominal:accusative", "hänet", "Akkusatiivi"),
            ("me", "nominal-plural:accusative", "meidät", "Akkusatiivi"),
            ("minä", "nominal:accusative", "minut", "Akkusatiivi"),
            ("sinä", "nominal:accusative", "sinut", "Akkusatiivi"),
            ("te", "nominal-plural:accusative", "teidät", "Akkusatiivi"),
        ])
        with open_connection(self.root / "data" / "content.sqlite") as database:
            personal_pronoun_plural_genitives = database.execute(
                """SELECT COUNT(*) FROM word_forms JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id
                   WHERE word_forms.card_key = 'nominal:genitive-plural'
                     AND vocabulary.finnish IN ('minä', 'sinä', 'hän', 'me', 'te', 'he')"""
            ).fetchone()[0]
        self.assertEqual(personal_pronoun_plural_genitives, 0)

    def test_ordinary_plural_forms_are_limited_to_supported_nominal_parts_of_speech(self) -> None:
        path = self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl"
        entries = [
            ("kana", "noun", "kanojen", "kanoja", "kanoissa"),
            ("pieni", "adj", "pienten", "pieniä", "pienissä"),
            ("kolme", "num", "kolmien", "kolmia", "kolmissa"),
            ("tämä", "det", "näiden", "näitä", "näissä"),
            ("Suomi", "name", "Suomien", "Suomeja", "Suomissa"),
            ("valmistunut", "verb", "valmistuneiden", "valmistuneita", "valmistuneissa"),
        ]
        with path.open("a", encoding="utf-8") as source:
            for word, pos, plural_genitive, plural_partitive, plural_inessive in entries:
                source.write(json.dumps({
                    "word": word,
                    "lang_code": "fi",
                    "pos": pos,
                    "forms": [
                        {"form": word, "source": "declension", "tags": ["nominative", "singular"]},
                        {"form": plural_genitive, "source": "declension", "tags": ["genitive", "plural"]},
                        {"form": plural_partitive, "source": "declension", "tags": ["partitive", "plural"]},
                        {"form": plural_inessive, "source": "declension", "tags": ["inessive", "plural"]},
                    ],
                }) + "\n")
            source.write(json.dumps({
                "word": "ne",
                "lang_code": "fi",
                "pos": "pron",
                "forms": [
                    {"form": "ne", "source": "declension", "tags": ["nominative", "plural"]},
                    {"form": "niiden", "source": "declension", "tags": ["genitive", "plural"]},
                    {"form": "niitä", "source": "declension", "tags": ["partitive", "plural"]},
                ],
            }) + "\n")
        self.write_sources("kana - chicken\npieni - small\nkolme - three\nne - they\ntämä - this\nSuomi - Finland\nvalmistunut - graduated\n")

        run_import(self.root)

        with open_connection(self.root / "data" / "content.sqlite") as database:
            forms = database.execute(
                "SELECT vocabulary.finnish, word_forms.form, word_forms.prompt_label FROM word_forms JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id WHERE word_forms.card_key = 'nominal:partitive-plural' ORDER BY vocabulary.finnish"
            ).fetchall()
            genitives = database.execute(
                "SELECT vocabulary.finnish, word_forms.form, word_forms.prompt_label FROM word_forms JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id WHERE word_forms.card_key = 'nominal:genitive-plural' ORDER BY vocabulary.finnish"
            ).fetchall()
            inessives = database.execute(
                "SELECT vocabulary.finnish, word_forms.form, word_forms.prompt_label FROM word_forms JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id WHERE word_forms.card_key = 'nominal:inessive-plural' ORDER BY vocabulary.finnish"
            ).fetchall()
            pronoun_genitives = database.execute(
                "SELECT vocabulary.finnish, word_forms.card_key, word_forms.form FROM word_forms JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id WHERE vocabulary.finnish = 'ne' AND word_forms.card_key LIKE '%:genitive'"
            ).fetchall()
        self.assertEqual(forms, [
            ("kana", "kanoja", "Partitiivi, monikko (mitä?)"),
            ("kolme", "kolmia", "Partitiivi, monikko (mitä?)"),
            ("pieni", "pieniä", "Partitiivi, monikko (mitä?)"),
            ("tämä", "näitä", "Partitiivi, monikko (mitä?)"),
        ])
        self.assertEqual(genitives, [
            ("kana", "kanojen", "Genetiivi, monikko (minkä?)"),
            ("kolme", "kolmien", "Genetiivi, monikko (minkä?)"),
            ("pieni", "pienten", "Genetiivi, monikko (minkä?)"),
            ("tämä", "näiden", "Genetiivi, monikko (minkä?)"),
        ])
        self.assertEqual(inessives, [
            ("kana", "kanoissa", "Inessiivi, monikko (missä?)"),
            ("kolme", "kolmissa", "Inessiivi, monikko (missä?)"),
            ("pieni", "pienissä", "Inessiivi, monikko (missä?)"),
            ("tämä", "näissä", "Inessiivi, monikko (missä?)"),
        ])
        self.assertEqual(pronoun_genitives, [("ne", "nominal-plural:genitive", "niiden")])

    def test_missing_kaikki_source_and_index_is_fatal_and_preserves_databases(self) -> None:
        self.write_sources("talo - house\n")
        (self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl").unlink()
        data_dir = self.root / "data"
        data_dir.mkdir()
        content_path, user_path = data_dir / "content.sqlite", data_dir / "users.sqlite"
        content_path.write_bytes(b"existing-content")
        user_path.write_bytes(b"persistent-user-data")
        with self.assertRaises(ImportValidationError) as raised:
            run_import(self.root)
        self.assertIn("missing Kaikki source and index", raised.exception.report.fatal_errors[0])
        self.assertEqual(content_path.read_bytes(), b"existing-content")
        self.assertEqual(user_path.read_bytes(), b"persistent-user-data")

    def test_learning_paths_import_ordered_set_membership_and_reject_invalid_references(self) -> None:
        words = ["talo", "ruoka", *[f"word-{number}" for number in range(1, 9)]]
        self.write_sources("".join(f"{word} - meaning\n" for word in words))
        sets = self.root / "learning-sets"
        sets.mkdir()
        for key, title in (("first", "First set"), ("second", "Second set")):
            (sets / f"{key}.md").write_text(
                f"---\nid: {key}\n---\n# {title}\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8"
            )
        paths = self.root / "learning-paths"
        paths.mkdir()
        (paths / "journey.md").write_text("---\nid: journey\nnext-path: next-journey\n---\n# My journey\n- first\n- second\n", encoding="utf-8")
        (paths / "next.md").write_text("---\nid: next-journey\n---\n# Next journey\n- second\n", encoding="utf-8")

        report = run_import(self.root)

        self.assertEqual(report.learning_path_file_count, 2)
        readiness = next(item for item in report.learning_path_readiness if item.key == "journey")
        self.assertNotIn("first", readiness.missing_profiles)
        self.assertNotIn("second", readiness.base_without_sentences)
        self.assertIn("word-1", readiness.missing_profiles)
        with open_connection(self.root / "data" / "content.sqlite") as database:
            self.assertEqual(database.execute("SELECT key, title, next_path_key FROM learning_paths ORDER BY key").fetchall(), [("journey", "My journey", "next-journey"), ("next-journey", "Next journey", None)])
            self.assertEqual(database.execute("SELECT grammar_thresholds_json FROM learning_paths WHERE key = 'journey'").fetchone()[0], "[20, 50, 100, 180, 300]")
            self.assertEqual(database.execute("SELECT set_key FROM learning_path_sets WHERE path_key = 'journey' ORDER BY ordinal").fetchall(), [("first",), ("second",)])

        (paths / "invalid.md").write_text("---\nid: invalid\nnext-path: missing-path\n---\n# Invalid\n- missing\n- first\n- first\n", encoding="utf-8")
        with self.assertRaises(ImportValidationError) as raised:
            run_import(self.root, dry_run=True)
        self.assertTrue(any("unknown learning-set ID 'missing'" in error for error in raised.exception.report.fatal_errors))
        self.assertTrue(any("duplicate learning-set ID 'first'" in error for error in raised.exception.report.fatal_errors))
        self.assertTrue(any("unknown next-path ID 'missing-path'" in error for error in raised.exception.report.fatal_errors))

    def test_learning_path_successors_reject_self_references_and_cycles(self) -> None:
        words = ["talo", *[f"word-{number}" for number in range(1, 10)]]
        self.write_sources("".join(f"{word} - meaning\n" for word in words))
        sets = self.root / "learning-sets"
        sets.mkdir()
        (sets / "first.md").write_text("---\nid: first\n---\n# First\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8")
        paths = self.root / "learning-paths"
        paths.mkdir()
        (paths / "self.md").write_text("---\nid: self\nnext-path: self\n---\n# Self\n- first\n", encoding="utf-8")
        (paths / "first.md").write_text("---\nid: first-path\nnext-path: second-path\n---\n# First path\n- first\n", encoding="utf-8")
        (paths / "second.md").write_text("---\nid: second-path\nnext-path: first-path\n---\n# Second path\n- first\n", encoding="utf-8")

        with self.assertRaises(ImportValidationError) as raised:
            run_import(self.root, dry_run=True)

        errors = raised.exception.report.fatal_errors
        self.assertTrue(any("next-path cannot reference itself" in error for error in errors))
        self.assertTrue(any("next-path cycle detected" in error for error in errors))

    def test_learning_path_grammar_thresholds_are_validated_and_persisted(self) -> None:
        words = ["talo", "ruoka", *[f"word-{number}" for number in range(1, 9)]]
        self.write_sources("".join(f"{word} - meaning\n" for word in words))
        sets = self.root / "learning-sets"
        sets.mkdir()
        (sets / "first.md").write_text(
            "---\nid: first\n---\n# First set\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8"
        )
        paths = self.root / "learning-paths"
        paths.mkdir()
        path = paths / "journey.md"
        path.write_text("---\nid: journey\ngrammar-thresholds: 15, 40, 80\n---\n# My journey\n- first\n", encoding="utf-8")

        run_import(self.root)
        with open_connection(self.root / "data" / "content.sqlite") as database:
            self.assertEqual(database.execute("SELECT grammar_thresholds_json FROM learning_paths WHERE key = 'journey'").fetchone()[0], "[15, 40, 80]")

        path.write_text("---\nid: journey\ngrammar-thresholds: 20, 20\n---\n# My journey\n- first\n", encoding="utf-8")
        with self.assertRaises(ImportValidationError) as raised:
            run_import(self.root, dry_run=True)
        self.assertTrue(any("grammar-thresholds must be one to five positive, strictly increasing integers" in error for error in raised.exception.report.fatal_errors))

    def test_frequency_error_preserves_existing_databases(self) -> None:
        self.write_sources("talo - house\n")
        data_dir = self.root / "data"
        data_dir.mkdir()
        content_path = data_dir / "content.sqlite"
        content_path.write_bytes(b"existing-content")
        (self.root / "frequency" / "fi_50k.txt").write_text("talo nope\n", encoding="utf-8")
        with patch("backend.pipeline.ensure_index") as ensure_index, patch("backend.pipeline.ensure_recommendation_index") as ensure_recommendation_index:
            with self.assertRaises(ImportValidationError):
                run_import(self.root)
        ensure_index.assert_not_called()
        ensure_recommendation_index.assert_not_called()
        self.assertEqual(content_path.read_bytes(), b"existing-content")

    def test_sentence_import_and_dry_run_preserve_content_and_user_data(self) -> None:
        self.write_sources("talo - house\n", {"lesson.txt": "Talo on suuri. - The house is big. / A large house.\n"})
        data_dir = self.root / "data"
        data_dir.mkdir()
        content_path, user_path = data_dir / "content.sqlite", data_dir / "users.sqlite"
        content_path.write_bytes(b"existing-content")
        user_path.write_bytes(b"persistent-user-data")
        run_import(self.root, dry_run=True)
        self.assertEqual(content_path.read_bytes(), b"existing-content")
        self.assertEqual(user_path.read_bytes(), b"persistent-user-data")

    def test_main_exits_non_zero_for_fatal_error(self) -> None:
        report = ImportReport(fatal_errors=["missing Kaikki source"])
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch("backend.pipeline.run_import", side_effect=ImportValidationError(report)), patch("sys.argv", ["pipeline"]), patch("sys.stdout", stdout), patch("sys.stderr", stderr):
            with self.assertRaises(SystemExit) as raised:
                main()
        self.assertEqual(raised.exception.code, 1)
        self.assertEqual(stdout.getvalue(), "")
        self.assertEqual(stderr.getvalue(), "Import failed: content validation errors found. See reports/import-report.md.\n")

    def test_main_points_to_the_report_without_printing_it(self) -> None:
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch("backend.pipeline.run_import", return_value=ImportReport()), patch("sys.argv", ["pipeline"]), patch("sys.stdout", stdout), patch("sys.stderr", stderr):
            main()

        self.assertEqual(stdout.getvalue(), "Import complete. See reports/import-report.md.\n")
        self.assertEqual(stderr.getvalue(), "")

    def test_report_renders_navigable_markdown_sections(self) -> None:
        report = ImportReport(
            fatal_errors=["missing Kaikki source"],
            skipped_lines=["dictionary.txt: line 2: empty field"],
        ).render(dry_run=True)

        self.assertTrue(report.startswith("# ToistoKone import report\n"))
        self.assertIn("## Import summary", report)
        self.assertIn("## Errors\n- missing Kaikki source", report)
        self.assertIn("## Diagnostics\n- dictionary.txt: line 2: empty field", report)


if __name__ == "__main__":
    unittest.main()
