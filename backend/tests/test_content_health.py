from __future__ import annotations

import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import hashlib
import sqlite3
from pathlib import Path

from backend.app.content_health import SentenceSupportIndex, analyze_content_health, analyze_learning_path_readiness, get_content_health, get_stored_content_health, get_stored_content_health_category
from backend.app.sentences import matches_form
from backend.app.config import Settings
from backend.app.auth import User
from backend.app.db import initialize_progress_database
from backend.app.main import app, content_health, learning_path_readiness, learning_path_readiness_detail
from backend.pipeline import run_import
from backend.tests.kaikki_fixture import write_kaikki
from backend.sqlite import open_connection


class ContentHealthTests(unittest.TestCase):
    def test_shared_sentence_support_index_preserves_token_and_multiword_matching(self) -> None:
        sentences = {
            "Talossa asun.": ["I live in the house."],
            "Eivät ole kotona.": ["They are not at home."],
            "Eivät olekaan kotona.": ["They are not home after all."],
        }
        support = SentenceSupportIndex(sentences)

        self.assertEqual(support.supporting_sentences("talossa"), frozenset({"Talossa asun."}))
        self.assertEqual(support.supporting_sentences("eivät ole"), frozenset({"Eivät ole kotona."}))
        self.assertEqual(support.tokens_by_sentence["Talossa asun."], {"talossa", "asun"})

        health = analyze_content_health(
            ["talo", "olla"],
            [("talo", "talossa", "Inessiivi"), ("olla", "eivät ole", "he ____")],
            sentences,
            sentence_support=support,
        )
        self.assertEqual([(item.form, item.sentence_count) for item in health.under_supported_forms], [("eivät ole", 1), ("talossa", 1)])

    def test_multiword_support_prefilters_by_tokens_before_exact_matching(self) -> None:
        sentences = {
            "Eivät ole kotona.": ["They are not at home."],
            "Eivät kyllä ole kotona.": ["They are not at home, certainly."],
            "Ole kotona.": ["Be at home."],
            "Eivät tule kotiin.": ["They are not coming home."],
        }
        support = SentenceSupportIndex(sentences)

        with patch("backend.app.content_health.matches_form", wraps=matches_form) as matcher:
            matches = support.supporting_sentences("eivät ole")

        self.assertEqual(matches, frozenset({"Eivät ole kotona."}))
        self.assertEqual({call.args[0] for call in matcher.call_args_list}, {
            "Eivät ole kotona.", "Eivät kyllä ole kotona.",
        })

    def test_analysis_counts_exact_support_and_ignores_untracked_tokens(self) -> None:
        health = analyze_content_health(
            ["talo", "New York", "ilman"],
            [("talo", "talossa", "Inessiivi (missä?)"), ("talo", "talosta", "Elatiivi (mistä?)")],
            {
                "Talossa asun.": ["I live in the house."],
                "Talo on suuri.": ["The house is large."],
                "New York on suuri.": ["New York is large."],
                "Irrallinen lause.": ["An unrelated sentence."],
            },
        )

        self.assertEqual([item.word for item in health.missing_profiles], ["ilman", "New York"])
        self.assertEqual([item.word for item in health.base_without_sentences], ["ilman"])
        self.assertEqual([(item.form, item.sentence_count) for item in health.under_supported_forms], [("talossa", 1), ("talosta", 0)])
        self.assertEqual([item.finnish for item in health.untracked_sentences], ["Irrallinen lause."])

    def test_prioritizes_coverage_and_untracked_sentences(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            progress_path = Path(directory) / "progress.sqlite"
            initialize_progress_database(progress_path)
            with open_connection(progress_path) as connection:
                connection.execute("INSERT INTO focus_vocabulary (base_word, requested_at) VALUES ('focus', '2026-01-01T00:00:00+00:00')")
                connection.execute(
                    """INSERT INTO card_progress (card_type, base_word, target_form, score, last_practiced_at)
                       VALUES ('vocabulary', 'recent', '', 1, '2026-02-01T00:00:00+00:00')"""
                )

            health = analyze_content_health(
                ["rare", "recent", "focus", "common", "unranked"],
                [("common", "commonform", "Test form")],
                {
                    "yleinen.": ["Common."],
                    "yleinen pieni.": ["Common small."],
                    "yleinen tuntematon.": ["Common unknown."],
                },
                progress_path=progress_path,
                frequency_ranks={"common": 1, "commonform": 2, "recent": 5, "rare": 50, "yleinen": 3, "pieni": 4},
            )

        self.assertEqual([item.word for item in health.missing_profiles], ["focus", "recent", "rare", "unranked"])
        self.assertEqual([item.priority_reason for item in health.missing_profiles[:3]], ["Focus word", "Practised recently", "Frequency rank #50"])
        self.assertEqual(health.under_supported_forms[0].priority_reason, "Frequency rank #2")
        self.assertEqual(
            [item.finnish for item in health.untracked_sentences],
            ["yleinen.", "yleinen pieni.", "yleinen tuntematon."],
        )

    def test_multiword_negative_form_tracks_its_exact_sentence(self) -> None:
        health = analyze_content_health(
            ["olla"],
            [("olla", "eivät ole", "he ____")],
            {"Eivät ole.": ["They are not."]},
        )

        self.assertEqual(health.untracked_sentences, [])
        self.assertEqual(health.under_supported_forms[0].sentence_count, 1)

    def test_recognized_multiword_negative_surface_tracks_only_its_exact_construction(self) -> None:
        health = analyze_content_health(
            ["tehdä"],
            [],
            {"Älä tee sitä.": ["Do not do that."], "Tee sitä.": ["Do that."]},
            recognized_surfaces=["älä tee"],
        )

        self.assertEqual([finding.finnish for finding in health.untracked_sentences], ["Tee sitä."])

    def test_recognized_command_surfaces_track_only_matching_sentences(self) -> None:
        health = analyze_content_health(
            ["olla"],
            [],
            {"Ole hiljaa.": ["Be quiet."], "Olisit hiljaa.": ["You should be quiet."]},
            recognized_surfaces=["ole"],
        )

        self.assertEqual([finding.finnish for finding in health.untracked_sentences], ["Olisit hiljaa."])

    def test_recognized_possessive_surfaces_track_only_matching_sentences(self) -> None:
        health = analyze_content_health(
            ["talo"],
            [],
            {"Taloni on pieni.": ["My house is small."], "Taloinen on pieni.": ["A house-like one is small."]},
            recognized_surfaces=["taloni"],
        )

        self.assertEqual([finding.finnish for finding in health.untracked_sentences], ["Taloinen on pieni."])

    def test_question_particle_tracks_known_stems_without_question_punctuation(self) -> None:
        health = analyze_content_health(
            ["haluta"],
            [("haluta", "haluat", "sinä ____")],
            {"Haluatko kahvia.": ["Do you want coffee?"], "Tunnetko minut?": ["Do you know me?"]},
            recognize_question_particles=True,
        )

        self.assertEqual([finding.finnish for finding in health.untracked_sentences], ["Tunnetko minut?"])

    def test_path_readiness_checks_only_reachable_families(self) -> None:
        words = ("talo", "kirja", "auto", "ruoka", "koulu")
        forms = [
            (word, "nominal:partitive", f"{word}a", "Partitiivi")
            for word in words
        ] + [
            (word, "nominal:inessive", f"{word}ssa", "Inessiivi")
            for word in words
        ]
        readiness = analyze_learning_path_readiness(
            [("short-path", "Short path", words, (5, 10))], forms,
            {"Talo on suuri.": ["The house is big."]},
        )[0]

        self.assertEqual(readiness.reachable_families, ["Core noun forms"])
        self.assertEqual(readiness.blocked_families, [])
        self.assertEqual({finding.form for finding in readiness.under_supported_forms}, {f"{word}a" for word in words})
        self.assertNotIn("talossa", {finding.form for finding in readiness.under_supported_forms})


class ContentHealthApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.root = root
        (root / "sentences").mkdir()
        (root / "frequency").mkdir()
        write_kaikki(root)
        (root / "frequency" / "fi_50k.txt").write_text("talo 10\nirrallinen 5\n", encoding="utf-8")
        (root / "dictionary.txt").write_text("talo - house\n", encoding="utf-8")
        (root / "sentences" / "lesson.txt").write_text("Talossa asun. - I live in the house.\nIrrallinen lause. - An unrelated sentence.\n", encoding="utf-8")
        initialize_progress_database(root / "data" / "progress.sqlite")
        with open_connection(root / "data" / "progress.sqlite") as connection:
            connection.execute("INSERT INTO focus_vocabulary (base_word, requested_at) VALUES ('talo', '2026-01-01T00:00:00+00:00')")
        self.progress_hash_before_import = hashlib.sha256((root / "data" / "progress.sqlite").read_bytes()).hexdigest()
        run_import(root)
        app.state.settings = Settings(20, 15, root / "data" / "content.sqlite", root / "data" / "progress.sqlite")

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_api_returns_summary_and_paginated_form_findings(self) -> None:
        response = content_health(SimpleNamespace(state=SimpleNamespace(user=User(1, "admin", is_admin=True))), "under_supported_forms", 0, 1)

        self.assertEqual(response.category, "under_supported_forms")
        self.assertGreater(response.summary.under_supported_forms, 0)
        self.assertEqual(len(response.findings), 1)
        self.assertEqual(response.total, len(get_content_health(app.state.settings.content_db_path, app.state.settings.user_db_path).under_supported_forms))
        self.assertEqual(response.findings[0].base_word, "talo")
        self.assertEqual(response.findings[0].priority_reason, "Focus word")

    def test_stored_category_reader_matches_full_health_without_loading_other_results(self) -> None:
        summary, findings = get_stored_content_health_category(
            app.state.settings.content_db_path, "under_supported_forms", app.state.settings.user_db_path,
        )
        full_health = get_stored_content_health(app.state.settings.content_db_path, app.state.settings.user_db_path)

        self.assertEqual(summary, full_health.summary())
        self.assertEqual([finding.__dict__ for finding in findings], [finding.__dict__ for finding in full_health.under_supported_forms])

    def test_import_report_renders_complete_content_health_sections(self) -> None:
        report = (self.root / "reports" / "import-report.md").read_text(encoding="utf-8")

        self.assertIn("## Content health", report)
        self.assertIn("- Words without usable Kaikki profiles: 0", report)
        self.assertIn("## Base words without supporting sentences", report)
        self.assertIn("## Form cards with fewer than two supporting sentences", report)
        self.assertIn("## Sentences without tracked vocabulary or forms", report)
        self.assertNotIn("Focus word", report)
        self.assertEqual(
            hashlib.sha256((self.root / "data" / "progress.sqlite").read_bytes()).hexdigest(),
            self.progress_hash_before_import,
        )

    def test_learning_path_readiness_routes_are_admin_only_and_return_path_findings(self) -> None:
        words = ["talo", *[f"word-{number}" for number in range(1, 10)]]
        (self.root / "dictionary.txt").write_text("".join(f"{word} - meaning\n" for word in words), encoding="utf-8")
        sets = self.root / "learning-sets"
        paths = self.root / "learning-paths"
        sets.mkdir(); paths.mkdir()
        (sets / "first.md").write_text("---\nid: first\n---\n# First\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8")
        (paths / "first.md").write_text("---\nid: first-path\ngrammar-thresholds: 5\n---\n# First path\n- first\n", encoding="utf-8")
        run_import(self.root)
        request = SimpleNamespace(state=SimpleNamespace(user=User(1, "admin", is_admin=True)))

        summary = learning_path_readiness(request)
        detail = learning_path_readiness_detail("first-path", request)

        self.assertEqual(summary.learning_paths[0].key, "first-path")
        self.assertEqual(detail.key, "first-path")
        self.assertGreaterEqual(detail.warning_count, 0)
        report = (self.root / "reports" / "import-report.md").read_text(encoding="utf-8")
        self.assertIn("## Learning path readiness", report)
        self.assertIn("### First path", report)
        with self.assertRaises(Exception):
            learning_path_readiness(SimpleNamespace(state=SimpleNamespace(user=User(2, "learner"))))
