from __future__ import annotations

import json
import random
import sqlite3
import tempfile
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from fractions import Fraction
from pathlib import Path

from backend.app.db import get_learning_journey_summary, get_path_grammar_focus, get_practice_context_revision, initialize_progress_database, list_focus_words, mark_grammar_guide_seen, record_answer, record_path_grammar_focus, request_focus_word, set_active_learning_path, set_active_learning_set
from backend.app.guidance import reading_break_guidance
from backend.app.models import CardReference
from backend.app.quiz import Candidate, _context_support, _government_guide_keys, _load_content, _select_diverse_new_vocabulary, _select_new_forms, _select_prior_set_base_vocabulary, _sentence_break_weight, _sentence_weight, _sentence_graph_segments, build_batch, build_sentence_break, select_candidates
from backend.pipeline import run_import
from backend.tests.kaikki_fixture import write_kaikki
from backend.sqlite import open_connection


class SentenceWeightTests(unittest.TestCase):
    def test_sentence_weight_counts_unmastered_families_once(self) -> None:
        families = {"tuttu": {"tuttu"}, "uusi": {"uusi"}, "toinen": {"toinen"}, "kolmas": {"kolmas"}}
        self.assertEqual(_sentence_weight("Tuttu uusi toinen kolmas.", families, {"tuttu"}), 1)


class GrammarFocusTests(unittest.TestCase):
    def test_active_path_new_form_slots_stay_in_the_selected_focus_family(self) -> None:
        candidates = [
            Candidate("word_form", "talo", "nominal:genitive", 0, None),
            Candidate("word_form", "kirja", "nominal:partitive", 0, None),
            Candidate("word_form", "talo", "nominal:inessive", 0, None),
            Candidate("word_form", "kirja", "nominal:elative", 0, None),
            Candidate("vocabulary", "uusi", "", 3, "2026-01-01T00:00:00+00:00"),
        ]
        selected = select_candidates(
            candidates, 5, random.Random(3), path_wide_form_admission=True,
            grammar_focus_family="nominal-core",
        )
        fresh_forms = [card for card in selected if card.card_type == "word_form" and card.last_practiced_at is None]
        self.assertTrue(fresh_forms)
        self.assertTrue(all(card.target_form in {"nominal:genitive", "nominal:partitive"} for card in fresh_forms))

    def test_focus_completes_after_each_initial_form_type_is_attempted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            progress = Path(directory) / "users.sqlite"
            initialize_progress_database(progress)
            record_path_grammar_focus(progress, "path", "nominal-core", 2, ("nominal:genitive", "nominal:partitive"))
            now = datetime.now(timezone.utc) + timedelta(seconds=1)
            for form in ("nominal:genitive", "nominal:partitive"):
                record_answer(progress, CardReference(type="word_form", base_word="talo", target_form=form), str(uuid.uuid4()), True, 0, now)
            focus = get_path_grammar_focus(progress, "path")
            self.assertIsNotNone(focus)
            self.assertEqual(focus["attempted_card_count"], 2)
            self.assertTrue(focus["complete"])


class VerbGovernmentGuideTests(unittest.TestCase):
    def test_matches_registered_verb_and_question_particle_variant(self) -> None:
        surfaces = {"partitive-verbs": {"odotan"}, "elative-verbs": {"pidän"}}
        self.assertEqual(_government_guide_keys("Odotanko sitä?", surfaces), {"partitive-verbs"})
        self.assertEqual(_government_guide_keys("Pidän siitä.", surfaces), {"elative-verbs"})

    def test_ignores_unrelated_sentence(self) -> None:
        self.assertEqual(_government_guide_keys("Talo on suuri.", {"partitive-verbs": {"haluat"}}), set())

    def test_matches_an_imperative_surface(self) -> None:
        self.assertEqual(_government_guide_keys("Mene kotiin!", {"imperative": {"mene"}}), {"imperative"})


class SentenceBreakWeightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.families = {
            "anchor": {"anchor"}, "mastered": {"mastered"},
            "new-one": {"new-one"}, "new-two": {"new-two"}, "new-three": {"new-three"},
        }

    def weight(self, sentence: str) -> int:
        return _sentence_break_weight(set(sentence.split()), self.families, {"anchor", "mastered"}, {"anchor"})

    def test_rewards_additional_mastered_families(self) -> None:
        self.assertGreater(self.weight("anchor mastered neutral"), self.weight("anchor neutral filler"))

    def test_allows_up_to_two_known_unmastered_families_before_sharp_penalty(self) -> None:
        self.assertGreater(self.weight("anchor new-one new-two neutral"), 0)
        self.assertGreater(self.weight("anchor new-one new-two neutral"), self.weight("anchor new-one new-two new-three"))

    def test_untracked_tokens_are_neutral(self) -> None:
        self.assertEqual(
            self.weight("anchor mastered neutral filler"),
            self.weight("anchor mastered other words"),
        )

    def test_active_learning_set_tokens_receive_a_bonus(self) -> None:
        baseline = _sentence_break_weight({"anchor", "neutral"}, self.families, {"anchor", "mastered"}, {"anchor"})
        prioritized = _sentence_break_weight({"anchor", "neutral"}, self.families, {"anchor", "mastered"}, {"anchor"}, {"neutral"})
        self.assertGreater(prioritized, baseline)


class SentenceGraphSegmentTests(unittest.TestCase):
    def test_links_single_and_multiword_sources_with_original_sentence_text(self) -> None:
        self.assertEqual(
            _sentence_graph_segments("Talo on suuri.", ["talo", "talo on", "on"]),
            [
                {"text": "Talo on", "word_graph_source": "talo on"},
                {"text": " suuri.", "word_graph_source": None},
            ],
        )

    def test_does_not_link_sources_embedded_in_longer_words(self) -> None:
        self.assertEqual(
            _sentence_graph_segments("Talossa on iso talo.", ["talo"]),
            [
                {"text": "Talossa on iso ", "word_graph_source": None},
                {"text": "talo", "word_graph_source": "talo"},
                {"text": ".", "word_graph_source": None},
            ],
        )


class ContextSupportTests(unittest.TestCase):
    def test_context_support_excludes_a_word_family_from_its_own_breadth(self) -> None:
        with open_connection(":memory:") as connection:
            connection.execute("CREATE TABLE sentence_tokens (sentence_id INTEGER, token_casefold TEXT)")
            connection.executemany(
                "INSERT INTO sentence_tokens VALUES (?, ?)",
                [(1, "auto"), (2, "auto"), (2, "talo")],
            )

            support = _context_support(connection, {"auto": {"auto"}, "talo": {"talo"}}, set())

        self.assertEqual(support["auto"], (1, 2, frozenset({"talo"}), 24))
        self.assertEqual(support["talo"], (1, 1, frozenset({"auto"}), 8))

    def test_context_support_rewards_sentences_with_mastered_families(self) -> None:
        with open_connection(":memory:") as connection:
            connection.execute("CREATE TABLE sentence_tokens (sentence_id INTEGER, token_casefold TEXT)")
            connection.executemany(
                "INSERT INTO sentence_tokens VALUES (?, ?)",
                [(1, "target"), (1, "known"), (2, "target"), (2, "unknown")],
            )

            support = _context_support(
                connection,
                {"target": {"target"}, "known": {"known"}, "unknown": {"unknown"}},
                {"known"},
            )

        self.assertEqual(support["target"][3], 24)


class QuizSelectionTests(unittest.TestCase):
    def test_new_vocabulary_uses_frequency_rank_without_changing_mix(self) -> None:
        candidates = [Candidate("vocabulary", "unranked", "", 0, None), Candidate("vocabulary", "rank-two", "", 0, None, 2), Candidate("vocabulary", "rank-one", "", 0, None, 1), Candidate("word_form", "root", "form", 0, None)]
        selected = select_candidates(candidates, 4, random.Random(7))
        self.assertEqual(sum(card.card_type == "vocabulary" for card in selected), 3)
        self.assertEqual({card.frequency_rank for card in selected if card.card_type == "vocabulary"}, {1, 2, None})

    def test_new_vocabulary_uses_context_within_a_frequency_band(self) -> None:
        candidates = [
            Candidate("vocabulary", "frequent", "", 0, None, 200, 0, 0),
            Candidate("vocabulary", "contextual", "", 0, None, 300, 3, 2),
            Candidate("vocabulary", "some-context", "", 0, None, 400, 2, 3),
        ]

        selected = select_candidates(candidates, 2, random.Random(7))

        self.assertEqual({card.base_word for card in selected}, {"contextual", "some-context"})

    def test_new_vocabulary_keeps_higher_frequency_bands_first(self) -> None:
        candidates = [
            Candidate("vocabulary", "very-common", "", 0, None, 100, 0, 0),
            Candidate("vocabulary", "contextual", "", 0, None, 101, 10, 10),
        ]

        selected = select_candidates(candidates, 1, random.Random(7))

        self.assertEqual(selected[0].base_word, "very-common")

    def test_new_vocabulary_prefers_reinforcement_quality_after_contextual_breadth(self) -> None:
        candidates = [
            Candidate("vocabulary", "more-sentences", "", 0, None, 200, 2, 3, frozenset(), 12),
            Candidate("vocabulary", "reinforcement-ready", "", 0, None, 300, 2, 1, frozenset(), 16),
        ]

        selected = select_candidates(candidates, 1, random.Random(7))

        self.assertEqual(selected[0].base_word, "reinforcement-ready")

    def test_new_vocabulary_prefers_a_different_context_neighborhood_after_relevance(self) -> None:
        candidates = [
            Candidate("vocabulary", "first", "", 0, None, 200, 2, 2, frozenset({"auto", "talo"})),
            Candidate("vocabulary", "overlapping", "", 0, None, 300, 2, 2, frozenset({"auto", "talo"})),
            Candidate("vocabulary", "diverse", "", 0, None, 400, 2, 2, frozenset({"ruoka", "ravintola"})),
        ]

        selected = select_candidates(candidates, 2, random.Random(7))

        self.assertEqual({card.base_word for card in selected}, {"first", "diverse"})

    def test_new_vocabulary_does_not_exclude_shared_neighborhoods(self) -> None:
        candidates = [
            Candidate("vocabulary", "first", "", 0, None, 200, 2, 2, frozenset({"auto"})),
            Candidate("vocabulary", "second", "", 0, None, 300, 2, 2, frozenset({"auto"})),
        ]

        selected = select_candidates(candidates, 2, random.Random(7))

        self.assertEqual({card.base_word for card in selected}, {"first", "second"})

    def test_new_vocabulary_adds_one_same_band_direct_companion_then_resumes_diversity(self) -> None:
        candidates = [
            Candidate("vocabulary", "first", "", 0, None, 200, 3, 3, frozenset({"auto"}), 10, frozenset({"companion"})),
            Candidate("vocabulary", "companion", "", 0, None, 300, 0, 0, frozenset({"auto"}), 0, frozenset({"first"})),
            Candidate("vocabulary", "diverse", "", 0, None, 400, 2, 2, frozenset({"ruoka"}), 5),
        ]

        selected = select_candidates(candidates, 3, random.Random(7))

        self.assertEqual({card.base_word for card in selected}, {"first", "companion", "diverse"})

    def test_new_vocabulary_does_not_promote_a_companion_from_a_lower_frequency_band(self) -> None:
        candidates = [
            Candidate("vocabulary", "first", "", 0, None, 100, 0, 0, frozenset(), 0, frozenset({"lower-band"})),
            Candidate("vocabulary", "lower-band", "", 0, None, 101, 0, 0, frozenset(), 0, frozenset({"first"})),
            Candidate("vocabulary", "contextual", "", 0, None, 102, 1, 1),
        ]

        selected = select_candidates(candidates, 2, random.Random(7))

        self.assertEqual({card.base_word for card in selected}, {"first", "contextual"})

    def test_focus_requests_take_vocabulary_slots_in_request_order(self) -> None:
        candidates = [
            Candidate("vocabulary", "ordinary", "", 0, None, 1),
            Candidate("vocabulary", "newer-focus", "", 0, None, 2, focus_requested_at="2026-01-02T00:00:00+00:00"),
            Candidate("vocabulary", "older-focus", "", 0, None, 3, focus_requested_at="2026-01-01T00:00:00+00:00"),
        ]

        selected = _select_diverse_new_vocabulary(candidates, 2)

        self.assertEqual([card.base_word for card in selected], ["older-focus", "newer-focus"])

    def test_focus_requests_are_not_displaced_by_a_chain_companion(self) -> None:
        candidates = [
            Candidate("vocabulary", "focus-one", "", 0, None, 100, chain_families=frozenset({"companion"}), focus_requested_at="2026-01-01T00:00:00+00:00"),
            Candidate("vocabulary", "companion", "", 0, None, 100),
            Candidate("vocabulary", "focus-two", "", 0, None, 100, focus_requested_at="2026-01-02T00:00:00+00:00"),
        ]

        selected = _select_diverse_new_vocabulary(candidates, 2)

        self.assertEqual([card.base_word for card in selected], ["focus-one", "focus-two"])

    def test_active_learning_set_words_follow_focus_requests_when_new_cards_are_selected(self) -> None:
        candidates = [
            Candidate("vocabulary", "ordinary", "", 0, None, 1),
            Candidate("vocabulary", "set-word", "", 0, None, 2, in_active_learning_set=True),
            Candidate("vocabulary", "focus", "", 0, None, 3, focus_requested_at="2026-01-01T00:00:00+00:00"),
        ]

        selected = _select_diverse_new_vocabulary(candidates, 2)

        self.assertEqual([card.base_word for card in selected], ["focus", "set-word"])

    def test_new_forms_are_selected_by_frequency_before_unranked_forms(self) -> None:
        candidates = [
            Candidate("word_form", "olla", "present-3sg", 0, None, 9),
            Candidate("word_form", "olla", "present-1pl", 0, None, 500),
            Candidate("word_form", "olla", "present-2pl", 0, None),
        ]

        selected = _select_new_forms(candidates, 3, random.Random(7))

        self.assertEqual([card.target_form for card in selected], ["present-3sg", "present-1pl", "present-2pl"])

    def test_active_learning_set_forms_precede_other_new_forms(self) -> None:
        candidates = [
            Candidate("word_form", "ordinary", "present-3sg", 0, None, 1),
            Candidate("word_form", "set-word", "present-1pl", 0, None, 500, in_active_learning_set=True),
        ]

        selected = _select_new_forms(candidates, 2, random.Random(7))

        self.assertEqual([card.base_word for card in selected], ["set-word", "ordinary"])

    def test_new_form_reservation_replaces_one_score_three_card(self) -> None:
        candidates = [
            *(Candidate("vocabulary", f"review-{index}", "", 1, f"2026-01-{index + 1:02d}T00:00:00+00:00") for index in range(14)),
            *(Candidate("vocabulary", f"mastered-{index}", "", 3, f"2026-02-{index + 1:02d}T00:00:00+00:00") for index in range(6)),
            Candidate("word_form", "olla", "present-3sg", 0, None, 1),
        ]

        selected = select_candidates(candidates, 20, random.Random(7))

        self.assertEqual(sum(card.score in (1, 2) for card in selected), 14)
        self.assertEqual(sum(card.score == 3 for card in selected), 5)
        self.assertEqual([(card.base_word, card.target_form) for card in selected if card.card_type == "word_form"], [("olla", "present-3sg")])

    def test_current_path_base_reservation_replaces_an_additional_score_three_card(self) -> None:
        candidates = [
            *(Candidate("vocabulary", f"review-{index}", "", 1, f"2026-01-{index + 1:02d}T00:00:00+00:00") for index in range(14)),
            *(Candidate("vocabulary", f"mastered-{index}", "", 3, f"2026-02-{index + 1:02d}T00:00:00+00:00") for index in range(6)),
            Candidate("word_form", "olla", "present-3sg", 0, None, 1),
            Candidate("vocabulary", "path-foundation", "", 0, None, 100, current_set_base=True),
        ]

        selected = select_candidates(candidates, 20, random.Random(7))

        self.assertEqual(sum(card.score in (1, 2) for card in selected), 14)
        self.assertEqual(sum(card.score == 3 for card in selected), 4)
        self.assertIn(("olla", "present-3sg"), {(card.base_word, card.target_form) for card in selected})
        self.assertIn("path-foundation", {card.base_word for card in selected})

    def test_prior_base_reservation_prefers_the_least_covered_released_set(self) -> None:
        candidates = [
            Candidate("vocabulary", "earlier-two", "", 0, None, 10, prior_set_base_priority=(Fraction(0.5), 2)),
            Candidate("vocabulary", "earlier-one", "", 0, None, 100, prior_set_base_priority=(Fraction(0.25), 1)),
        ]

        selected = _select_prior_set_base_vocabulary(candidates, 1)

        self.assertEqual([card.base_word for card in selected], ["earlier-one"])

    def test_every_third_batch_adds_an_earlier_set_base_card(self) -> None:
        candidates = [
            *(Candidate("vocabulary", f"review-{index}", "", 1, f"2026-01-{index + 1:02d}T00:00:00+00:00") for index in range(14)),
            *(Candidate("vocabulary", f"mastered-{index}", "", 3, f"2026-02-{index + 1:02d}T00:00:00+00:00") for index in range(6)),
            Candidate("word_form", "olla", "present-3sg", 0, None, 1),
            Candidate("vocabulary", "current", "", 0, None, 100, current_set_base=True),
            Candidate("vocabulary", "earlier", "", 0, None, 10, prior_set_base_priority=(Fraction(0.25), 1)),
        ]

        selected = select_candidates(candidates, 20, random.Random(7), prior_base_due=True)

        self.assertEqual(sum(card.score == 3 for card in selected), 3)
        self.assertTrue({"current", "earlier"}.issubset({card.base_word for card in selected}))

    def test_prior_base_replaces_the_regular_slot_when_current_set_has_none(self) -> None:
        candidates = [
            *(Candidate("vocabulary", f"review-{index}", "", 1, f"2026-01-{index + 1:02d}T00:00:00+00:00") for index in range(14)),
            *(Candidate("vocabulary", f"mastered-{index}", "", 3, f"2026-02-{index + 1:02d}T00:00:00+00:00") for index in range(6)),
            Candidate("vocabulary", "earlier", "", 0, None, 10, prior_set_base_priority=(Fraction(0.25), 1)),
        ]

        selected = select_candidates(candidates, 20, random.Random(7), prior_base_due=True)

        self.assertEqual(sum(card.score == 3 for card in selected), 5)
        self.assertEqual(sum(card.base_word == "earlier" for card in selected), 1)

    def test_attempted_score_zero_form_does_not_reserve_an_introduction_slot(self) -> None:
        candidates = [
            *(Candidate("vocabulary", f"review-{index}", "", 1, f"2026-01-{index + 1:02d}T00:00:00+00:00") for index in range(14)),
            *(Candidate("vocabulary", f"mastered-{index}", "", 3, f"2026-02-{index + 1:02d}T00:00:00+00:00") for index in range(6)),
            Candidate("word_form", "olla", "present-3sg", 0, "2026-03-01T00:00:00+00:00", 1),
        ]

        selected = select_candidates(candidates, 20, random.Random(7))

        self.assertEqual(sum(card.score in (1, 2) for card in selected), 14)
        self.assertEqual(sum(card.score == 3 for card in selected), 6)
        self.assertNotIn(("olla", "present-3sg"), {(card.base_word, card.target_form) for card in selected})

    def test_issued_score_zero_form_does_not_reserve_another_introduction_slot(self) -> None:
        candidates = [
            *(Candidate("vocabulary", f"review-{index}", "", 1, f"2026-01-{index + 1:02d}T00:00:00+00:00") for index in range(14)),
            *(Candidate("vocabulary", f"mastered-{index}", "", 3, f"2026-02-{index + 1:02d}T00:00:00+00:00") for index in range(6)),
            Candidate("word_form", "olla", "present-3sg", 0, None, 1, form_introduced_at="2026-03-01T00:00:00+00:00"),
        ]

        selected = select_candidates(candidates, 20, random.Random(7))

        self.assertEqual(sum(card.score in (1, 2) for card in selected), 14)
        self.assertEqual(sum(card.score == 3 for card in selected), 6)

    def test_path_wide_form_admission_accelerates_after_released_base_progress(self) -> None:
        candidates = [
            *(Candidate("vocabulary", f"review-{index}", "", 2, f"2026-01-{index + 1:02d}T00:00:00+00:00") for index in range(14)),
            *(Candidate("vocabulary", f"mastered-{index}", "", 3, f"2026-02-{index + 1:02d}T00:00:00+00:00") for index in range(6)),
            Candidate("vocabulary", "current-new", "", 0, None, current_set_base=True),
            *(Candidate("vocabulary", f"current-known-{index}", "", 2, None, current_set_base=True) for index in range(5)),
            Candidate("word_form", "olla", "verb:present-3sg", 0, None, 1),
            Candidate("word_form", "talo", "nominal:partitive", 0, None, 2),
        ]

        selected = select_candidates(candidates, 20, random.Random(7), path_wide_form_admission=True)

        forms = [card for card in selected if card.card_type == "word_form"]
        self.assertEqual(len(forms), 2)
        self.assertEqual(sum(card.score in (1, 2) for card in selected), 14)
        self.assertEqual(sum(card.score == 3 for card in selected), 3)
        self.assertIn("current-new", {card.base_word for card in selected})

    def test_path_wide_form_admission_spreads_grammar_then_form_then_base_word(self) -> None:
        candidates = [
            Candidate("word_form", "old-word", "nominal:partitive", 3, None, form_introduced_at="2026-01-01T00:00:00+00:00"),
            Candidate("word_form", "old-word", "nominal:genitive", 0, None, 2),
            Candidate("word_form", "new-word", "nominal:partitive", 0, None, 10),
            Candidate("word_form", "new-word", "nominal:genitive", 0, None, 20),
            Candidate("word_form", "verb-word", "verb:present-3sg", 0, None, 1),
        ]

        selected = select_candidates(candidates, 1, random.Random(7), path_wide_form_admission=True)

        self.assertEqual([(card.base_word, card.target_form) for card in selected], [("verb-word", "verb:present-3sg")])

    def test_path_wide_form_admission_prefers_the_least_covered_form_type_within_a_family(self) -> None:
        candidates = [
            Candidate("word_form", "old-word", "nominal:partitive", 3, None, form_introduced_at="2026-01-01T00:00:00+00:00"),
            Candidate("word_form", "new-word", "nominal:partitive", 0, None),
            Candidate("word_form", "old-word", "nominal:genitive", 0, None),
            Candidate("word_form", "new-word", "nominal:genitive", 0, None),
        ]

        selected = select_candidates(candidates, 1, random.Random(7), path_wide_form_admission=True)

        self.assertEqual([(card.base_word, card.target_form) for card in selected], [("new-word", "nominal:genitive")])

    def test_path_wide_form_admission_prefers_the_least_exposed_base_word_within_a_form_type(self) -> None:
        candidates = [
            Candidate("word_form", "old-word", "nominal:partitive", 0, None),
            Candidate("word_form", "new-word", "nominal:partitive", 0, None),
            Candidate("word_form", "old-word", "nominal:genitive", 3, None, form_introduced_at="2026-01-01T00:00:00+00:00"),
            Candidate("word_form", "old-word", "nominal:accusative", 3, None, form_introduced_at="2026-01-01T00:00:00+00:00"),
        ]

        selected = select_candidates(candidates, 1, random.Random(7), path_wide_form_admission=True)

        self.assertEqual([(card.base_word, card.target_form) for card in selected], [("new-word", "nominal:partitive")])

    def test_path_wide_form_admission_keeps_one_slot_below_released_base_progress_threshold(self) -> None:
        candidates = [
            *(Candidate("vocabulary", f"review-{index}", "", 1, f"2026-01-{index + 1:02d}T00:00:00+00:00") for index in range(14)),
            *(Candidate("vocabulary", f"mastered-{index}", "", 3, f"2026-02-{index + 1:02d}T00:00:00+00:00") for index in range(6)),
            Candidate("vocabulary", "current-new", "", 0, None, current_set_base=True),
            *(Candidate("vocabulary", f"current-known-{index}", "", 2 if index < 2 else 0, None, current_set_base=True) for index in range(4)),
            Candidate("word_form", "olla", "verb:present-3sg", 0, None, 1),
            Candidate("word_form", "talo", "nominal:partitive", 0, None, 2),
        ]

        selected = select_candidates(candidates, 20, random.Random(7), path_wide_form_admission=True)

        self.assertEqual(sum(card.card_type == "word_form" for card in selected), 1)
        self.assertEqual(sum(card.score in (1, 2) for card in selected), 14)
        self.assertEqual(sum(card.score == 3 for card in selected), 4)

    def test_accelerated_form_slot_returns_to_reinforcement_when_only_one_form_is_available(self) -> None:
        candidates = [
            *(Candidate("vocabulary", f"review-{index}", "", 1, f"2026-01-{index + 1:02d}T00:00:00+00:00") for index in range(14)),
            *(Candidate("vocabulary", f"mastered-{index}", "", 3, f"2026-02-{index + 1:02d}T00:00:00+00:00") for index in range(6)),
            Candidate("vocabulary", "current-new", "", 0, None, current_set_base=True),
            *(Candidate("vocabulary", f"current-known-{index}", "", 2, None, current_set_base=True) for index in range(5)),
            Candidate("word_form", "olla", "verb:present-3sg", 0, None, 1),
        ]

        selected = select_candidates(candidates, 20, random.Random(7), path_wide_form_admission=True)

        self.assertEqual(sum(card.card_type == "word_form" for card in selected), 1)
        self.assertEqual(sum(card.score == 3 for card in selected), 4)

    def test_new_form_reservation_uses_active_set_and_frequency_priority(self) -> None:
        candidates = [
            Candidate("word_form", "ordinary", "present-3sg", 0, None, 1),
            Candidate("word_form", "set-word", "present-1pl", 0, None, 500, in_active_learning_set=True),
        ]

        selected = select_candidates(candidates, 1, random.Random(7))

        self.assertEqual([(card.base_word, card.target_form) for card in selected], [("set-word", "present-1pl")])

    def test_overdue_form_precedes_an_ordinary_active_set_form(self) -> None:
        candidates = [
            Candidate("word_form", "overdue", "present-3sg", 0, None, 500, form_available_batch_count=3, form_available_since="2026-01-01T00:00:00+00:00"),
            Candidate("word_form", "set-word", "present-1pl", 0, None, 1, in_active_learning_set=True),
        ]

        selected = select_candidates(candidates, 1, random.Random(7))

        self.assertEqual([(card.base_word, card.target_form) for card in selected], [("overdue", "present-3sg")])

    def test_oldest_overdue_form_precedes_newer_overdue_forms(self) -> None:
        candidates = [
            Candidate("word_form", "newer", "present-3sg", 0, None, 1, form_available_batch_count=3, form_available_since="2026-02-01T00:00:00+00:00"),
            Candidate("word_form", "older", "present-1pl", 0, None, 500, form_available_batch_count=3, form_available_since="2026-01-01T00:00:00+00:00"),
        ]

        selected = select_candidates(candidates, 1, random.Random(7))

        self.assertEqual([(card.base_word, card.target_form) for card in selected], [("older", "present-1pl")])

    def test_new_form_reservation_keeps_total_score_zero_cards_at_five(self) -> None:
        candidates = [
            Candidate("word_form", f"word-{index}", "present-3sg", 0, None, index + 1)
            for index in range(10)
        ]

        selected = select_candidates(candidates, 20, random.Random(7))

        self.assertEqual(len(selected), 5)
        self.assertEqual(len({(card.card_type, card.base_word, card.target_form) for card in selected}), 5)

    def test_new_form_reservation_adds_a_form_without_displacing_multiple_cards(self) -> None:
        candidates = [
            Candidate("vocabulary", f"word-{index}", "", 0, None, 100 + index)
            for index in range(4)
        ] + [
            Candidate("word_form", "olla", "present-3sg", 0, None, 1),
            Candidate("word_form", "olla", "present-1sg", 0, None, 2),
            Candidate("word_form", "olla", "present-1pl", 0, None, 3),
            Candidate("word_form", "olla", "present-2pl", 0, None, 4),
        ]
        selected = select_candidates(candidates, 5, random.Random(11))

        self.assertGreaterEqual(sum(card.card_type == "word_form" for card in selected), 1)
        selected_form_ranks = sorted(card.frequency_rank for card in selected if card.card_type == "word_form")
        self.assertEqual(selected_form_ranks, list(range(1, len(selected_form_ranks) + 1)))


class VocabularyOptionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        (root / "sentences").mkdir()
        (root / "frequency").mkdir()
        (root / "frequency" / "fi_50k.txt").write_text("vai 100\ntai 90\nranta 80\ntuli 70\n", encoding="utf-8")
        (root / "dictionary.txt").write_text("vai - or\ntai - or\nranta - beach\ntuli - fire\n", encoding="utf-8")
        write_kaikki(root)
        run_import(root)
        self.content = root / "data" / "content.sqlite"
        self.progress = root / "data" / "progress.sqlite"
        initialize_progress_database(self.progress)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_identical_meaning_group_is_not_a_vocabulary_distractor(self) -> None:
        question = next(
            question for question in build_batch(self.content, self.progress, 4, random.Random(7))
            if question["card"]["base_word"] == "vai"
        )

        texts = [option["text"] for option in question["options"]]
        self.assertEqual(texts.count("or"), 1)
        self.assertEqual(len(texts), len(set(texts)))


class GrammarBatchTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary_directory.name)
        self.core_nouns = ("talo", "ruoka", "auto", "kirja", "koira")
        self.core_verbs = ("tehdä", "olla", "puhua", "mennä", "tulla")
        (self.root / "sentences").mkdir()
        (self.root / "frequency").mkdir()
        (self.root / "frequency" / "fi_50k.txt").write_text("talo 100\ntehdä 90\n", encoding="utf-8")
        (self.root / "dictionary.txt").write_text(
            "".join(f"{word} - meaning\n" for word in (*self.core_nouns, *self.core_verbs)),
            encoding="utf-8",
        )
        (self.root / "sentences" / "lesson.txt").write_text("Talossa asun. - I live in the house.\nTalo on suuri. - The house is big.\n", encoding="utf-8")
        write_kaikki(self.root)
        self._append_journey_compatible_kaikki_entries()
        run_import(self.root)
        self.content = self.root / "data" / "content.sqlite"
        self.progress = self.root / "data" / "progress.sqlite"
        initialize_progress_database(self.progress)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def master(self, word: str) -> None:
        for attempt in range(3):
            record_answer(self.progress, CardReference(type="vocabulary", base_word=word), f"{word}-{attempt}", True, cooldown_minutes=0)

    def master_form(self, word: str, card_key: str) -> None:
        for attempt in range(3):
            record_answer(self.progress, CardReference(type="word_form", base_word=word, target_form=card_key), f"{word}-{card_key}-{attempt}", True, cooldown_minutes=0)

    def _append_journey_compatible_kaikki_entries(self) -> None:
        nominal_forms = {
            "talo": ("talot", "talon", "taloa", "talossa", "talosta", "taloon", "talolla", "talolta", "talolle", "talona", "taloksi", "talojen", "taloja", "taloissa", "taloista", "taloihin", "taloilla", "taloilta", "taloille"),
            "ruoka": ("ruoat", "ruoan", "ruokaa", "ruoassa", "ruoasta", "ruokaan", "ruoalla", "ruoalta", "ruoalle", "ruokana", "ruoaksi", "ruokien", "ruokia", "ruoissa", "ruoista", "ruokiin", "ruoilla", "ruoilta", "ruoille"),
            "auto": ("autot", "auton", "autoa", "autossa", "autosta", "autoon", "autolla", "autolta", "autolle", "autona", "autoksi", "autojen", "autoja", "autoissa", "autoista", "autoihin", "autoilla", "autoilta", "autoille"),
            "kirja": ("kirjat", "kirjan", "kirjaa", "kirjassa", "kirjasta", "kirjaan", "kirjalla", "kirjalta", "kirjalle", "kirjana", "kirjaksi", "kirjojen", "kirjoja", "kirjoissa", "kirjoista", "kirjoihin", "kirjoilla", "kirjoilta", "kirjoille"),
            "koira": ("koirat", "koiran", "koiraa", "koirassa", "koirasta", "koiraan", "koiralla", "koiralta", "koiralle", "koirana", "koiraksi", "koirien", "koiria", "koirissa", "koirista", "koiriin", "koirilla", "koirilta", "koirille"),
        }
        nominal_tags = (
            ("nominative", "plural"), ("genitive", "singular"), ("partitive", "singular"),
            ("inessive", "singular"), ("elative", "singular"), ("illative", "singular"),
            ("adessive", "singular"), ("ablative", "singular"), ("allative", "singular"),
            ("essive", "singular"), ("translative", "singular"), ("genitive", "plural"),
            ("partitive", "plural"), ("inessive", "plural"), ("elative", "plural"),
            ("illative", "plural"), ("adessive", "plural"), ("ablative", "plural"), ("allative", "plural"),
        )
        entries = [
            {"word": word, "lang_code": "fi", "pos": "noun", "forms": [
                {"form": word, "source": "declension", "tags": ["nominative", "singular"]},
                *[{"form": form, "source": "declension", "tags": list(tags)} for form, tags in zip(forms, nominal_tags)],
            ]}
            for word, forms in nominal_forms.items()
        ]
        negative_past_forms = {
            "olla": ("en ollut", "et ollut", "ei ollut", "emme olleet", "ette olleet", "eivät olleet"),
            "puhua": ("en puhunut", "et puhunut", "ei puhunut", "emme puhuneet", "ette puhuneet", "eivät puhuneet"),
            "mennä": ("en mennyt", "et mennyt", "ei mennyt", "emme menneet", "ette menneet", "eivät menneet"),
            "tulla": ("en tullut", "et tullut", "ei tullut", "emme tulleet", "ette tulleet", "eivät tulleet"),
        }
        negative_past_tags = (
            ("indicative", "negative", "past", "first-person", "singular"),
            ("indicative", "negative", "past", "second-person", "singular"),
            ("indicative", "negative", "past", "third-person", "singular"),
            ("indicative", "negative", "past", "first-person", "plural"),
            ("indicative", "negative", "past", "second-person", "plural"),
            ("indicative", "negative", "past", "third-person", "plural"),
        )
        for word, forms in {
            "olla": ("olen", "olet", "on", "emme ole", "et ole", "ei ole", "ollaan"),
            "puhua": ("puhun", "puhut", "puhuu", "emme puhu", "et puhu", "ei puhu", "puhutaan"),
            "mennä": ("menen", "menet", "menee", "emme mene", "et mene", "ei mene", "mennään"),
            "tulla": ("tulen", "tulet", "tulee", "emme tule", "et tule", "ei tule", "tullaan"),
        }.items():
            entries.append({"word": word, "lang_code": "fi", "pos": "verb", "forms": [
                {"form": forms[0], "source": "conjugation", "tags": ["indicative", "present", "first-person", "singular"]},
                {"form": forms[1], "source": "conjugation", "tags": ["indicative", "present", "second-person", "singular"]},
                {"form": forms[2], "source": "conjugation", "tags": ["indicative", "present", "third-person", "singular"]},
                {"form": forms[3], "source": "conjugation", "tags": ["indicative", "negative", "present", "first-person", "plural"]},
                {"form": forms[4], "source": "conjugation", "tags": ["indicative", "negative", "present", "second-person", "singular"]},
                {"form": forms[5], "source": "conjugation", "tags": ["indicative", "negative", "present", "third-person", "singular"]},
                {"form": forms[6], "source": "conjugation", "tags": ["indicative", "present", "passive"]},
                *[{"form": form, "source": "conjugation", "tags": list(tags)} for form, tags in zip(negative_past_forms[word], negative_past_tags)],
            ]})
        path = self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl"
        with path.open("a", encoding="utf-8") as source:
            source.write("".join(json.dumps(entry, ensure_ascii=False) + "\n" for entry in entries))

    def activate_journey(self, thresholds: tuple[int, ...], extra_words: tuple[str, ...] = ()) -> None:
        words = (*self.core_nouns, *self.core_verbs, *extra_words)
        learning_sets = self.root / "learning-sets"
        learning_sets.mkdir(exist_ok=True)
        learning_sets.joinpath("test-core.md").write_text(
            "---\nid: test-core\n---\n# Test core\n\n" + "".join(f"- {word}\n" for word in words),
            encoding="utf-8",
        )
        learning_paths = self.root / "learning-paths"
        learning_paths.mkdir(exist_ok=True)
        learning_paths.joinpath("test-path.md").write_text(
            "---\nid: test-path\ngrammar-thresholds: " + ", ".join(str(value) for value in thresholds)
            + "\n---\n# Test path\n\n- test-core\n",
            encoding="utf-8",
        )
        run_import(self.root)
        set_active_learning_path(self.content, self.progress, "test-path")

    def master_words(self, words: tuple[str, ...]) -> None:
        for word in words:
            self.master(word)

    def test_mastered_forms_use_contextual_sentences_and_fall_back_to_grammar_prompts(self) -> None:
        before = build_batch(self.content, self.progress, 20, random.Random(3))
        self.assertFalse(any(question["card"]["type"] == "word_form" for question in before))
        self.activate_journey((1, 2))
        self.master_words(self.core_nouns)
        self.master_words(self.core_verbs)
        _, _, _, _, _, _, candidates, _, _ = _load_content(self.content, self.progress)
        self.assertTrue(any(
            candidate.card_type == "word_form"
            and candidate.base_word == "talo"
            and candidate.target_form == "nominal:nominative-plural"
            for candidate in candidates
        ))
        self.master_form("talo", "nominal:inessive")
        self.master_form("tehdä", "verb:present-3sg")
        questions = build_batch(self.content, self.progress, 100, random.Random(3))
        inessive = next(
            question for question in questions
            if question["card"] == {"type": "word_form", "base_word": "talo", "target_form": "nominal:inessive"}
        )
        verb = next(
            question for question in questions
            if question["card"] == {"type": "word_form", "base_word": "tehdä", "target_form": "verb:present-3sg"}
        )
        self.assertEqual(inessive["prompt"], "____ asun.")
        self.assertIsNone(inessive["hint"])
        self.assertEqual(inessive["english_translations"], ["I live in the house."])
        self.assertEqual(verb["hint"], "tehdä")
        self.assertEqual(verb["prompt"], "hän ____")
        self.assertEqual(verb["english_translations"], [])

    def test_seen_sentence_note_attaches_to_a_contextual_cloze_card(self) -> None:
        guides = self.root / "grammar-guides"
        guides.mkdir()
        (guides / "objects.md").write_text(
            "---\nid: finnish-objects\nkind: awareness\ntriggers: nominal:genitive\nsummary: Object forms.\n"
            "example: Näen talon. | I see the house.\nexample: Näen taloa. | I see the house.\n---\n\n# Objects\n",
            encoding="utf-8",
        )
        notes = self.root / "sentence-notes"
        notes.mkdir()
        (notes / "talossa.md").write_text(
            "---\nid: talossa-asun\nsentence: Talossa asun.\nguide: finnish-objects\nsummary: An inessive reminder.\n---\n\n# Why talossa?\n\nA short explanation.\n",
            encoding="utf-8",
        )
        run_import(self.root)
        self.activate_journey((1, 2))
        self.master_words(self.core_nouns)
        self.master_words(self.core_verbs)
        self.master_form("talo", "nominal:inessive")
        self.assertTrue(mark_grammar_guide_seen(self.content, self.progress, "finnish-objects"))

        question = next(
            item for item in build_batch(self.content, self.progress, 100, random.Random(3))
            if item["card"] == {"type": "word_form", "base_word": "talo", "target_form": "nominal:inessive"}
        )

        self.assertEqual(question["prompt"], "____ asun.")
        self.assertEqual(question["sentence_notes"], [{
            "key": "talossa-asun", "guide_key": "finnish-objects", "title": "Why talossa?",
            "summary": "An inessive reminder.", "details_markdown": "A short explanation.",
        }])

    def test_focus_request_is_consumed_only_when_its_card_enters_a_batch(self) -> None:
        request_focus_word(self.content, self.progress, "talo")

        questions = build_batch(self.content, self.progress, 20, random.Random(3))

        self.assertTrue(any(question["card"] == {"type": "vocabulary", "base_word": "talo", "target_form": ""} for question in questions))
        self.assertEqual(list_focus_words(self.content, self.progress), [])

    def test_questions_explain_their_journey_role(self) -> None:
        request_focus_word(self.content, self.progress, "talo")

        question = next(question for question in build_batch(self.content, self.progress, 20, random.Random(3)) if question["card"]["base_word"] == "talo")

        self.assertEqual(question["journey_explanation"]["role"], "focus")
        self.assertEqual(question["journey_explanation"]["mode_label"], "Free practice")
        self.assertIn("focus word", question["journey_explanation"]["reason"])

    def test_journey_summary_reports_free_and_path_frontiers(self) -> None:
        free = get_learning_journey_summary(self.content, self.progress)
        self.assertEqual(free["mode"], "free_practice")
        self.assertEqual(free["next_threshold"], 20)

        self.activate_journey((1, 2))
        self.master_words(self.core_nouns)
        path = get_learning_journey_summary(self.content, self.progress)

        self.assertEqual(path["mode"], "learning_path")
        self.assertEqual(path["scope_label"], "Test path")
        self.assertTrue(any(family["state"] == "available" for family in path["families"]))

        set_active_learning_path(self.content, self.progress, None)
        set_active_learning_set(self.content, self.progress, "test-core")
        standalone = get_learning_journey_summary(self.content, self.progress)
        self.assertEqual(standalone["mode"], "learning_set")
        self.assertEqual(standalone["next_threshold"], 7)
        self.assertEqual(standalone["remaining_score_two_words"], 2)

    def test_forms_only_entries_unlock_forms_without_a_vocabulary_card(self) -> None:
        path = self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl"
        with path.open("a", encoding="utf-8") as source:
            source.write('{"word":"Helsinki","lang_code":"fi","pos":"name","forms":[{"form":"Helsinki","source":"declension","tags":["nominative","singular"]},{"form":"Helsingin","source":"declension","tags":["genitive","singular"]},{"form":"Helsingissä","source":"declension","tags":["inessive","singular"]}]}\n')
        with (self.root / "dictionary.txt").open("a", encoding="utf-8") as dictionary:
            dictionary.write("Helsinki - Helsinki\n")
        self.activate_journey((1, 2), ("Helsinki",))
        self.master_words(self.core_nouns)

        vocabulary, quizzable_vocabulary, _, _, _, _, candidates, _, _ = _load_content(self.content, self.progress)

        self.assertIn("Helsinki", vocabulary)
        self.assertNotIn("Helsinki", quizzable_vocabulary)
        self.assertFalse(any(candidate.card_type == "vocabulary" and candidate.base_word == "Helsinki" for candidate in candidates))
        helsinki_candidates = {
            candidate.target_form for candidate in candidates
            if candidate.card_type == "word_form" and candidate.base_word == "Helsinki"
        }
        self.assertEqual(helsinki_candidates, {"nominal:genitive", "nominal:inessive"})

    def test_journey_frontiers_cover_active_paths_standalone_sets_and_free_practice(self) -> None:
        (self.root / "dictionary.txt").write_text(
            "talo - house\nruoka - food\nauto - car\nkirja - book\nkoira - dog\nextra-one - one\nextra-two - two\nextra-three - three\nextra-four - four\nextra-five - five\noutside - outside\n",
            encoding="utf-8",
        )
        with (self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl").open("a", encoding="utf-8") as source:
            source.write(
                '{"word":"kirja","lang_code":"fi","pos":"noun","forms":['
                '{"form":"kirja","source":"declension","tags":["nominative","singular"]},'
                '{"form":"kirjan","source":"declension","tags":["genitive","singular"]},'
                '{"form":"kirjaa","source":"declension","tags":["partitive","singular"]},'
                '{"form":"kirjat","source":"declension","tags":["nominative","plural"]},'
                '{"form":"kirjassa","source":"declension","tags":["inessive","singular"]}]}' + "\n"
                '{"word":"koira","lang_code":"fi","pos":"noun","forms":['
                '{"form":"koira","source":"declension","tags":["nominative","singular"]},'
                '{"form":"koiran","source":"declension","tags":["genitive","singular"]},'
                '{"form":"koiraa","source":"declension","tags":["partitive","singular"]},'
                '{"form":"koirat","source":"declension","tags":["nominative","plural"]},'
                '{"form":"koirassa","source":"declension","tags":["inessive","singular"]}]}' + "\n"
            )
        learning_sets = self.root / "learning-sets"
        learning_sets.mkdir()
        learning_sets.joinpath("core.md").write_text(
            "---\nid: core\n---\n# Core\n- talo\n- ruoka\n- auto\n- kirja\n- koira\n- extra-one\n- extra-two\n- extra-three\n- extra-four\n- extra-five\n",
            encoding="utf-8",
        )
        learning_paths = self.root / "learning-paths"
        learning_paths.mkdir()
        learning_paths.joinpath("path.md").write_text(
            "---\nid: path\ngrammar-thresholds: 1, 2\n---\n# Path\n- core\n",
            encoding="utf-8",
        )
        run_import(self.root)
        set_active_learning_path(self.content, self.progress, "path")
        revision_before = get_practice_context_revision(self.content, self.progress)
        for word in ("talo", "ruoka", "auto", "kirja", "koira"):
            self.master(word)

        _, _, _, _, _, _, candidates, _, _ = _load_content(self.content, self.progress)
        form_candidates = {
            (candidate.base_word, candidate.target_form)
            for candidate in candidates if candidate.card_type == "word_form"
        }
        self.assertIn(("talo", "nominal:inessive"), form_candidates)
        self.assertNotIn(("outside", ""), {(candidate.base_word, candidate.target_form) for candidate in candidates})
        self.assertNotIn(("talo", "nominal:adessive"), form_candidates)
        self.assertNotEqual(revision_before, get_practice_context_revision(self.content, self.progress))

        set_active_learning_path(self.content, self.progress, None)
        _, _, _, _, _, _, free_candidates, _, _ = _load_content(self.content, self.progress)
        self.assertFalse(any(candidate.card_type == "word_form" for candidate in free_candidates))

        self.master("extra-one")
        self.master("extra-two")
        set_active_learning_set(self.content, self.progress, "core")
        _, _, _, _, _, _, set_candidates, _, _ = _load_content(self.content, self.progress)
        set_forms = {
            (candidate.base_word, candidate.target_form)
            for candidate in set_candidates if candidate.card_type == "word_form"
        }
        self.assertIn(("talo", "nominal:genitive"), set_forms)
        self.assertNotIn(("talo", "nominal:inessive"), set_forms)
        self.assertIn(("outside", ""), {(candidate.base_word, candidate.target_form) for candidate in set_candidates})

    def test_matching_form_cards_include_grammar_guide_metadata(self) -> None:
        directory = self.root / "grammar-guides"
        directory.mkdir()
        for form, title in (("genitive", "Genetiivi"), ("partitive", "Partitiivi"), ("inessive", "Inessiivi"), ("elative", "Elatiivi"), ("illative", "Illatiivi"), ("allative", "Allatiivi"), ("essive", "Essiivi"), ("translative", "Translatiivi"), ("inessive-plural", "Inessiivi, monikko"), ("elative-plural", "Elatiivi, monikko"), ("illative-plural", "Illatiivi, monikko"), ("adessive-plural", "Adessiivi, monikko"), ("ablative-plural", "Ablatiivi, monikko"), ("allative-plural", "Allatiivi, monikko")):
            (directory / f"{form}.md").write_text(
                f"---\nid: nominal-{form}\nform: nominal:{form}\nsummary: {title} summary.\n"
                "example: Kirja pöydälle. | A book onto the table.\n"
                "example: Anna se opettajalle. | Give it to the teacher.\n---\n\n"
                f"# {title}\n\nMore detail.\n",
                encoding="utf-8",
            )
        self.activate_journey((1, 2, 3, 4))
        self.master_words(self.core_nouns)
        with open_connection(self.content) as database:
            form_cards = database.execute(
                "SELECT vocabulary.finnish, word_forms.card_key FROM word_forms JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id"
            ).fetchall()
        plural_inner_cards = {"nominal:inessive-plural", "nominal:elative-plural", "nominal:illative-plural"}
        for base_word, card_key in form_cards:
            if base_word == "talo" and card_key in plural_inner_cards:
                continue
            self.master_form(base_word, card_key)
        questions = build_batch(self.content, self.progress, 100, random.Random(4))
        guides = {
            question["card"]["target_form"]: question["grammar_guides"]
            for question in questions if question["grammar_guides"]
        }
        plural_inessive = next(
            question for question in questions
            if question["card"]["target_form"] == "nominal:inessive-plural"
        )
        self.assertIn("nominal:inessive-plural", guides)
        self.assertEqual(plural_inessive["grammar_guides"], [{
            "key": "nominal-inessive-plural", "kind": "form", "title": "Inessiivi, monikko", "summary": "Inessiivi, monikko summary.",
            "examples": [
                {"finnish": "Kirja pöydälle.", "english": "A book onto the table."},
                {"finnish": "Anna se opettajalle.", "english": "Give it to the teacher."},
            ],
            "seen": False,
        }])

    def test_present_passive_cards_include_grammar_guide_metadata(self) -> None:
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "present-passive.md").write_text(
            "---\nid: verb-present-passive\nform: verb:present-passive\nsummary: Present passive summary.\n"
            "example: Tehdään ruokaa. | Let's make food.\n"
            "example: Suomessa puhutaan suomea. | Finnish is spoken in Finland.\n---\n\n"
            "# Present passive\n\nMore detail.\n",
            encoding="utf-8",
        )
        self.activate_journey((1, 2, 3, 4))
        self.master_words(self.core_verbs)
        record_answer(
            self.progress,
            CardReference(type="word_form", base_word="tehdä", target_form="verb:present-passive"),
            "passive-progress", True, cooldown_minutes=0,
        )

        passive = next(
            question for question in build_batch(self.content, self.progress, 100, random.Random(8))
            if question["card"] == {"type": "word_form", "base_word": "tehdä", "target_form": "verb:present-passive"}
        )

        self.assertEqual(passive["prompt"], "passiivi ____")
        self.assertEqual(passive["grammar_guides"], [{
            "key": "verb-present-passive", "kind": "form", "title": "Present passive", "summary": "Present passive summary.",
            "examples": [
                {"finnish": "Tehdään ruokaa.", "english": "Let's make food."},
                {"finnish": "Suomessa puhutaan suomea.", "english": "Finnish is spoken in Finland."},
            ],
            "seen": False,
        }])

    def test_negative_present_cards_include_grammar_guide_metadata(self) -> None:
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "present-negative.md").write_text(
            "---\nid: verb-present-negative\nkind: awareness\n"
            "triggers: verb:negative-present-1sg, verb:negative-present-2sg, verb:negative-present-3sg, verb:negative-present-1pl, verb:negative-present-2pl, verb:negative-present-3pl\n"
            "summary: Present negative summary.\n"
            "example: En tee töitä. | I am not working.\n"
            "example: He eivät ole kotona. | They are not at home.\n---\n\n"
            "# Present negatives\n\nMore detail.\n",
            encoding="utf-8",
        )
        self.activate_journey((1,))
        self.master_words(self.core_verbs)
        record_answer(
            self.progress,
            CardReference(type="word_form", base_word="tehdä", target_form="verb:negative-present-1sg"),
            "negative-progress", True, cooldown_minutes=0,
        )
        self.master_form("tehdä", "verb:present-1sg")
        self.master_form("tehdä", "verb:present-2sg")

        negative = next(
            question for question in build_batch(self.content, self.progress, 100, random.Random(8))
            if question["card"] == {"type": "word_form", "base_word": "tehdä", "target_form": "verb:negative-present-1sg"}
        )

        self.assertEqual(negative["prompt"], "minä ____")
        self.assertEqual(negative["hint"], "tehdä")
        self.assertIn("en tee", [option["text"] for option in negative["options"]])
        self.assertEqual(negative["grammar_guides"][0]["key"], "verb-present-negative")

    def test_negative_past_cards_include_grammar_guide_metadata(self) -> None:
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "past-negative.md").write_text(
            "---\nid: verb-past-negative\nkind: awareness\n"
            "triggers: verb:negative-past-1sg, verb:negative-past-2sg, verb:negative-past-3sg, verb:negative-past-1pl, verb:negative-past-2pl, verb:negative-past-3pl\n"
            "summary: Past negative summary.\n"
            "example: En tehnyt läksyjä. | I did not do homework.\n"
            "example: He eivät menneet kouluun. | They did not go to school.\n---\n\n"
            "# Past negatives\n\nMore detail.\n",
            encoding="utf-8",
        )
        self.activate_journey((1, 2, 3))
        self.master_words(self.core_verbs)
        record_answer(
            self.progress,
            CardReference(type="word_form", base_word="tehdä", target_form="verb:negative-past-1sg"),
            "negative-past-progress", True, cooldown_minutes=0,
        )

        negative = next(
            question for question in build_batch(self.content, self.progress, 100, random.Random(9))
            if question["card"] == {"type": "word_form", "base_word": "tehdä", "target_form": "verb:negative-past-1sg"}
        )

        self.assertEqual(negative["prompt"], "minä ____")
        self.assertEqual(negative["hint"], "tehdä")
        self.assertIn("en tehnyt", [option["text"] for option in negative["options"]])
        self.assertEqual(negative["grammar_guides"][0]["key"], "verb-past-negative")

    def test_possessive_suffix_guide_matches_a_contextual_sentence(self) -> None:
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "possessive.md").write_text(
            "---\nid: possessive-suffixes\nkind: awareness\nsentence: possessive\nsummary: Possession.\n"
            "example: Taloni on pieni. | My house is small.\nexample: Talonsa on uusi. | Their house is new.\n---\n\n# Possession\n",
            encoding="utf-8",
        )
        (self.root / "sentences" / "possessive.txt").write_text("Talossa taloni on. - My house is in the house.\n", encoding="utf-8")
        (self.root / "sentences" / "lesson.txt").write_text("", encoding="utf-8")
        self.activate_journey((1, 2))
        self.master_words(self.core_nouns)
        self.master_form("talo", "nominal:inessive")

        question = next(
            item for item in build_batch(self.content, self.progress, 1000, random.Random(4))
            if item["card"]["target_form"] == "nominal:inessive" and item["hint"] is None and "taloni" in item["prompt"].casefold()
        )

        self.assertEqual(question["grammar_guides"][0]["key"], "possessive-suffixes")
        self.assertTrue(question["grammar_guides"][0]["sentence_specific"])

    def test_form_cards_include_multiple_grammar_guides_in_key_order(self) -> None:
        directory = self.root / "grammar-guides"
        directory.mkdir()
        for key, title in (("nominal-partitive-extra", "Partitiivi in context"), ("nominal-partitive", "Partitiivi")):
            (directory / f"{key}.md").write_text(
                f"---\nid: {key}\nform: nominal:partitive\nsummary: {title} summary.\n"
                "example: Juon vettä. | I drink water.\n"
                "example: Syön leipää. | I eat bread.\n---\n\n"
                f"# {title}\n\nMore detail.\n",
                encoding="utf-8",
            )
        self.activate_journey((1,))
        self.master_words(self.core_nouns)
        record_answer(
            self.progress,
            CardReference(type="word_form", base_word="talo", target_form="nominal:partitive"),
            "partitive-progress", True, cooldown_minutes=0,
        )
        partitive = next(
            question for question in build_batch(self.content, self.progress, 100, random.Random(9))
            if question["card"] == {"type": "word_form", "base_word": "talo", "target_form": "nominal:partitive"}
        )
        self.assertEqual([guide["key"] for guide in partitive["grammar_guides"]], [
            "nominal-partitive", "nominal-partitive-extra",
        ])

    def test_direct_guides_precede_awareness_guides_for_the_same_card(self) -> None:
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "present.md").write_text(
            "---\nid: verb-present-first-person\nform: verb:present-1sg\nsummary: Present form.\n"
            "example: Minä teen ruokaa. | I make food.\n"
            "example: Minä juon vettä. | I drink water.\n---\n\n# Present tense\n\nDetails.\n",
            encoding="utf-8",
        )
        (directory / "question-particle.md").write_text(
            "---\nid: question-particle\nkind: awareness\n"
            "sentence: question-particle\nsummary: Ask a question.\n"
            "example: Teenkö ruokaa? | Shall I make food?\n"
            "example: Teetkö ruokaa? | Do you make food?\n---\n\n# Question particle\n\nDetails.\n",
            encoding="utf-8",
        )
        self.activate_journey((1,))
        self.master_words(self.core_verbs)
        record_answer(
            self.progress,
            CardReference(type="word_form", base_word="tehdä", target_form="verb:present-1sg"),
            "present-progress", True, cooldown_minutes=0,
        )
        present = next(
            question for question in build_batch(self.content, self.progress, 100, random.Random(10))
            if question["card"] == {"type": "word_form", "base_word": "tehdä", "target_form": "verb:present-1sg"}
        )
        self.assertEqual([(guide["key"], guide["kind"]) for guide in present["grammar_guides"]], [
            ("verb-present-first-person", "form"),
        ])

    def test_question_particle_guide_matches_only_a_contextual_question_sentence(self) -> None:
        (self.root / "sentences" / "lesson.txt").write_text("Oletko talossa? - Are you in the house?\n", encoding="utf-8")
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "question-particle.md").write_text(
            "---\nid: question-particle\nkind: awareness\nsentence: question-particle\nsummary: Ask a question.\n"
            "example: Haluatko kahvia? | Do you want coffee?\nexample: Onko tämä hyvä? | Is this good?\n---\n\n# Question particle\n\nDetails.\n",
            encoding="utf-8",
        )
        self.activate_journey((1, 2))
        self.master_words(self.core_nouns)
        self.master_form("talo", "nominal:inessive")

        question = next(
            item for item in build_batch(self.content, self.progress, 100, random.Random(3))
            if item["card"] == {"type": "word_form", "base_word": "talo", "target_form": "nominal:inessive"}
        )

        self.assertEqual(question["prompt"], "Oletko ____?")
        self.assertEqual([(guide["key"], guide["sentence_specific"]) for guide in question["grammar_guides"]], [("question-particle", True)])

    def test_sentence_surface_guide_introduces_once_in_clozes_and_reading_breaks(self) -> None:
        (self.root / "sentences" / "lesson.txt").write_text(
            "Talossa asun vieläkin. - I still live in the house.\n", encoding="utf-8"
        )
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "emphasis.md").write_text(
            "---\nid: emphasis-particle-kin\nkind: awareness\nsentence: surfaces\n"
            "surfaces: vieläkin, minäkin\nsummary: Notice -kin.\n"
            "example: Talossa asun vieläkin. | I still live in the house.\n"
            "example: Minäkin opiskelen suomea. | I study Finnish too.\n---\n\n# Emphasis particle\n",
            encoding="utf-8",
        )
        self.activate_journey((1, 2))
        self.master_words(self.core_nouns)
        self.master_form("talo", "nominal:inessive")

        question = next(
            item for item in build_batch(self.content, self.progress, 100, random.Random(3))
            if item["card"] == {"type": "word_form", "base_word": "talo", "target_form": "nominal:inessive"}
        )
        self.assertEqual(question["prompt"], "____ asun vieläkin.")
        self.assertEqual([(guide["key"], guide["sentence_specific"]) for guide in question["grammar_guides"]], [("emphasis-particle-kin", True)])
        self.assertEqual(question["guidance"]["automatic"], [{"source": "guide", "key": "emphasis-particle-kin"}])

        reading_break = build_sentence_break(self.content, self.progress, limit=1, rng=random.Random(3))
        self.assertEqual([(guide["key"], guide["sentence_specific"]) for guide in reading_break[0]["grammar_guides"]], [("emphasis-particle-kin", True)])
        self.assertEqual(reading_break_guidance(reading_break)["automatic"], [{"source": "guide", "key": "emphasis-particle-kin"}])

        self.assertTrue(mark_grammar_guide_seen(self.content, self.progress, "emphasis-particle-kin"))
        repeated = next(
            item for item in build_batch(self.content, self.progress, 100, random.Random(3))
            if item["card"] == {"type": "word_form", "base_word": "talo", "target_form": "nominal:inessive"}
        )
        self.assertEqual(repeated["guidance"]["automatic"], [])

    def test_sentence_surface_guide_does_not_match_an_unapproved_kin_lookalike(self) -> None:
        (self.root / "sentences" / "lesson.txt").write_text("Jokin on talossa. - Something is in the house.\n", encoding="utf-8")
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "emphasis.md").write_text(
            "---\nid: emphasis-particle-kin\nkind: awareness\nsentence: surfaces\n"
            "surfaces: vieläkin\nsummary: Notice -kin.\n"
            "example: Talossa asun vieläkin. | I still live in the house.\n"
            "example: Minäkin opiskelen suomea. | I study Finnish too.\n---\n\n# Emphasis particle\n",
            encoding="utf-8",
        )
        self.activate_journey((1, 2))
        self.master_words(self.core_nouns)
        self.master_form("talo", "nominal:inessive")

        question = next(
            item for item in build_batch(self.content, self.progress, 100, random.Random(3))
            if item["card"] == {"type": "word_form", "base_word": "talo", "target_form": "nominal:inessive"}
        )
        self.assertEqual(question["prompt"], "Jokin on ____.")
        self.assertEqual(question["grammar_guides"], [])

    def test_negative_imperative_guide_waits_for_its_affirmative_prerequisite(self) -> None:
        (self.root / "sentences" / "lesson.txt").write_text("Älä tee sitä talossa. - Do not do that in the house.\n", encoding="utf-8")
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "imperative.md").write_text(
            "---\nid: imperative\nkind: awareness\nsentence: imperative\nsummary: Commands.\n"
            "example: Tee se. | Do it.\nexample: Tehkää se. | Do it, everyone.\n---\n\n# Commands\n",
            encoding="utf-8",
        )
        (directory / "negative-imperative.md").write_text(
            "---\nid: negative-imperative\nkind: awareness\nsentence: negative-imperative\nrequires: imperative\nsummary: Negative commands.\n"
            "example: Älä tee sitä. | Do not do that.\nexample: Älkää tehkö sitä. | Do not do that, everyone.\n---\n\n# Negative commands\n",
            encoding="utf-8",
        )
        run_import(self.root)
        self.activate_journey((1, 2))
        self.master_words(self.core_nouns)
        self.master_form("talo", "nominal:inessive")

        question = next(
            item for item in build_batch(self.content, self.progress, 100, random.Random(3))
            if item["card"] == {"type": "word_form", "base_word": "talo", "target_form": "nominal:inessive"}
        )
        self.assertEqual(question["prompt"], "Älä tee sitä ____.")
        self.assertEqual(question["grammar_guides"], [])

        self.assertTrue(mark_grammar_guide_seen(self.content, self.progress, "imperative"))
        question = next(
            item for item in build_batch(self.content, self.progress, 100, random.Random(3))
            if item["card"] == {"type": "word_form", "base_word": "talo", "target_form": "nominal:inessive"}
        )
        self.assertEqual([(guide["key"], guide["sentence_specific"]) for guide in question["grammar_guides"]], [("negative-imperative", True)])

    def test_partitive_predicative_awareness_guide_accompanies_the_partitive_guide(self) -> None:
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "partitive.md").write_text(
            "---\nid: nominal-partitive\nform: nominal:partitive\nsummary: Partitive form.\n"
            "example: Juon kahvia. | I drink coffee.\nexample: Ostan leipää. | I buy bread.\n---\n\n# Partitiivi\n",
            encoding="utf-8",
        )
        (directory / "predicative.md").write_text(
            "---\nid: predicative-partitive\nkind: awareness\ntriggers: nominal:partitive\nsummary: After olla.\n"
            "example: Auto on punainen. | The car is red.\nexample: Maito on punaista. | The milk is red.\n---\n\n# After olla\n",
            encoding="utf-8",
        )
        self.activate_journey((1,))
        self.master_words(self.core_nouns)
        record_answer(
            self.progress,
            CardReference(type="word_form", base_word="talo", target_form="nominal:partitive"),
            "partitive-predicative-progress", True, cooldown_minutes=0,
        )

        partitive = next(
            question for question in build_batch(self.content, self.progress, 100, random.Random(12))
            if question["card"] == {"type": "word_form", "base_word": "talo", "target_form": "nominal:partitive"}
        )

        self.assertEqual([(guide["key"], guide["kind"]) for guide in partitive["grammar_guides"]], [
            ("nominal-partitive", "form"), ("predicative-partitive", "awareness"),
        ])

    def test_word_targeted_guide_waits_for_prerequisites_and_excludes_other_words(self) -> None:
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "essive.md").write_text(
            "---\nid: nominal-essive\nform: nominal:essive\nsummary: Essive form.\n"
            "example: Talona se toimii. | It works as a house.\nexample: Koira on ystävänä. | The dog is a friend.\n---\n\n# Essiivi\n",
            encoding="utf-8",
        )
        (directory / "inessive.md").write_text(
            "---\nid: nominal-inessive\nform: nominal:inessive\nsummary: Inessive form.\n"
            "example: Talossa asun. | I live in the house.\nexample: Koirassa on voimaa. | There is strength in a dog.\n---\n\n# Inessiivi\n",
            encoding="utf-8",
        )
        (directory / "talo.md").write_text(
            "---\nid: talo-time\nkind: awareness\ntriggers: nominal:essive, nominal:inessive\nwords: talo\n"
            "requires: nominal-essive, nominal-inessive\nsummary: Talo-specific guide.\n"
            "example: Talona se toimii. | It works as a house.\nexample: Talossa asun. | I live in the house.\n---\n\n# Talo guide\n",
            encoding="utf-8",
        )
        run_import(self.root)
        self.activate_journey((1, 2, 3))
        self.master_words(self.core_nouns)
        record_answer(
            self.progress,
            CardReference(type="word_form", base_word="talo", target_form="nominal:essive"),
            "word-targeted-guide", True, cooldown_minutes=0,
        )
        record_answer(
            self.progress,
            CardReference(type="word_form", base_word="ruoka", target_form="nominal:essive"),
            "other-word-guide", True, cooldown_minutes=0,
        )

        before_prerequisites = next(
            question for question in build_batch(self.content, self.progress, 100, random.Random(12))
            if question["card"] == {"type": "word_form", "base_word": "talo", "target_form": "nominal:essive"}
        )
        self.assertEqual([guide["key"] for guide in before_prerequisites["grammar_guides"]], ["nominal-essive"])

        self.assertTrue(mark_grammar_guide_seen(self.content, self.progress, "nominal-essive"))
        self.assertTrue(mark_grammar_guide_seen(self.content, self.progress, "nominal-inessive"))
        after_prerequisites = next(
            question for question in build_batch(self.content, self.progress, 100, random.Random(12))
            if question["card"] == {"type": "word_form", "base_word": "talo", "target_form": "nominal:essive"}
        )
        self.assertEqual([guide["key"] for guide in after_prerequisites["grammar_guides"]], ["nominal-essive", "talo-time"])

        other_word = next(
            question for question in build_batch(self.content, self.progress, 100, random.Random(12))
            if question["card"] == {"type": "word_form", "base_word": "ruoka", "target_form": "nominal:essive"}
        )
        self.assertEqual([guide["key"] for guide in other_word["grammar_guides"]], ["nominal-essive"])

    def test_vieda_tuoda_direction_guide_targets_only_their_present_forms(self) -> None:
        with (self.root / "dictionary.txt").open("a", encoding="utf-8") as dictionary:
            dictionary.write("viedä - take away\ntuoda - bring\n")
        with (self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl").open("a", encoding="utf-8") as source:
            for word, forms in {
                "viedä": ("vien", "viet", "vie", "viemme", "viette", "vievät"),
                "tuoda": ("tuon", "tuot", "tuo", "tuomme", "tuotte", "tuovat"),
            }.items():
                source.write(json.dumps({"word": word, "lang_code": "fi", "pos": "verb", "forms": [
                    {"form": form, "source": "conjugation", "tags": ["indicative", "present", person, number]}
                    for form, person, number in zip(forms, ("first-person", "second-person", "third-person", "first-person", "second-person", "third-person"), ("singular", "singular", "singular", "plural", "plural", "plural"))
                ]}, ensure_ascii=False) + "\n")
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "direction.md").write_text(
            "---\nid: vieda-tuoda-direction\nkind: awareness\n"
            "triggers: verb:present-1sg, verb:present-2sg, verb:present-3sg, verb:present-1pl, verb:present-2pl, verb:present-3pl\n"
            "words: viedä, tuoda\nsummary: Direction.\n"
            "example: Vien sen sinne. | I take it there.\nexample: Tuon sen tänne. | I bring it here.\n---\n\n# Viedä and tuoda\n",
            encoding="utf-8",
        )
        run_import(self.root)
        self.activate_journey((1,), ("viedä", "tuoda"))
        self.master_words((*self.core_verbs, "viedä"))
        record_answer(self.progress, CardReference(type="word_form", base_word="viedä", target_form="verb:present-1sg"), "vieda-present", True, cooldown_minutes=0)
        record_answer(self.progress, CardReference(type="word_form", base_word="tehdä", target_form="verb:present-1sg"), "tehda-present", True, cooldown_minutes=0)

        questions = build_batch(self.content, self.progress, 100, random.Random(12))
        vieda = next(question for question in questions if question["card"] == {"type": "word_form", "base_word": "viedä", "target_form": "verb:present-1sg"})
        tehda = next(question for question in questions if question["card"] == {"type": "word_form", "base_word": "tehdä", "target_form": "verb:present-1sg"})
        self.assertIn("vieda-tuoda-direction", [guide["key"] for guide in vieda["grammar_guides"]])
        self.assertNotIn("vieda-tuoda-direction", [guide["key"] for guide in tehda["grammar_guides"]])

    def test_sentence_break_uses_mastered_base_words_and_forms_and_ignores_stale_progress(self) -> None:
        self.assertEqual(build_sentence_break(self.content, self.progress), [])
        self.master("talo")
        self.master_form("talo", "nominal:inessive")
        for attempt in range(3):
            record_answer(
                self.progress,
                CardReference(type="vocabulary", base_word="removed-word"),
                f"removed-{attempt}",
                True,
                cooldown_minutes=0,
            )

        sentences = build_sentence_break(self.content, self.progress)

        self.assertEqual({sentence["finnish"] for sentence in sentences}, {"Talossa asun.", "Talo on suuri."})
        by_finnish = {sentence["finnish"]: sentence["english_translations"] for sentence in sentences}
        self.assertEqual(by_finnish["Talossa asun."], ["I live in the house."])
        self.assertEqual(by_finnish["Talo on suuri."], ["The house is big."])

    def test_sentence_break_includes_authored_word_graph_segments(self) -> None:
        (self.root / "word-graph.md").write_text("talo on - suuri\ntalo - talossa\n", encoding="utf-8")
        run_import(self.root)
        self.master("talo")

        sentence = next(
            item for item in build_sentence_break(self.content, self.progress, limit=10, rng=random.Random(1))
            if item["finnish"] == "Talo on suuri."
        )

        self.assertEqual(sentence["graph_segments"], [
            {"text": "Talo on", "word_graph_source": "talo on"},
            {"text": " suuri.", "word_graph_source": None},
        ])

    def test_searching_elative_guide_requires_elative_basics_and_matching_verb(self) -> None:
        (self.root / "sentences" / "lesson.txt").write_text(
            "Hän etsii työtä talosta. - He/she is looking for work from the house.\n", encoding="utf-8"
        )
        guides = self.root / "grammar-guides"
        guides.mkdir()
        project_root = Path(__file__).resolve().parents[2]
        for name in ("nominal-elative.md", "searching-elative-location.md"):
            (guides / name).write_text((project_root / "grammar-guides" / name).read_text(encoding="utf-8"), encoding="utf-8")
        with (self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl").open("a", encoding="utf-8") as source:
            source.write(json.dumps({
                "word": "etsiä", "lang_code": "fi", "pos": "verb", "forms": [{
                    "form": "etsii", "source": "conjugation", "tags": ["indicative", "present", "third-person", "singular"],
                }],
            }, ensure_ascii=False) + "\n")
        run_import(self.root)
        self.activate_journey((1, 2))
        self.master_words(self.core_nouns)
        self.master_form("talo", "nominal:elative")

        before = next(question for question in build_batch(self.content, self.progress, 100, random.Random(3)) if question["card"] == {
            "type": "word_form", "base_word": "talo", "target_form": "nominal:elative",
        })
        self.assertNotIn("searching-elative-location", [guide["key"] for guide in before["grammar_guides"]])

        self.assertTrue(mark_grammar_guide_seen(self.content, self.progress, "nominal-elative"))
        after = next(question for question in build_batch(self.content, self.progress, 100, random.Random(3)) if question["card"] == {
            "type": "word_form", "base_word": "talo", "target_form": "nominal:elative",
        })
        self.assertIn("searching-elative-location", [guide["key"] for guide in after["grammar_guides"]])
        self.assertEqual(_government_guide_keys("Hän tulee talosta.", {"searching-elative-location": {"etsii"}}), set())

    def test_sentence_break_attaches_spoken_finnish_guide_after_standard_form_is_mastered(self) -> None:
        (self.root / "sentences" / "spoken.txt").write_text("Mä oon täällä. - I am here.\n", encoding="utf-8")
        (self.root / "puhekieli").mkdir()
        (self.root / "puhekieli" / "mappings.md").write_text(
            "| Kirjakieli | Puhekieli |\n| --- | --- |\n| olen | oon |\n", encoding="utf-8"
        )
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "spoken.md").write_text(
            "---\nid: puhekieli\nkind: awareness\nsentence: spoken\nsummary: Spoken Finnish.\n"
            "example: Mä oon täällä. | I am here.\nexample: Sä oot täällä. | You are here.\n---\n\n# Spoken Finnish\n",
            encoding="utf-8",
        )
        run_import(self.root)
        self.master_form("olla", "verb:present-1sg")

        sentences = build_sentence_break(self.content, self.progress, limit=10, rng=random.Random(1))

        spoken = next(sentence for sentence in sentences if sentence["finnish"] == "Mä oon täällä.")
        self.assertEqual(spoken["grammar_guides"], [{
            "key": "puhekieli", "kind": "awareness", "title": "Spoken Finnish", "summary": "Spoken Finnish.",
            "examples": [
                {"finnish": "Mä oon täällä.", "english": "I am here."},
                {"finnish": "Sä oot täällä.", "english": "You are here."},
            ],
            "seen": False,
            "sentence_specific": True,
        }])

    def test_sentence_note_requires_its_parent_guide_to_be_seen(self) -> None:
        guides = self.root / "grammar-guides"
        guides.mkdir()
        (guides / "objects.md").write_text(
            "---\nid: finnish-objects\nkind: awareness\ntriggers: nominal:genitive\nsummary: Object forms.\n"
            "example: Näen talon. | I see the house.\nexample: Näen taloa. | I see the house.\n---\n\n# Objects\n",
            encoding="utf-8",
        )
        notes = self.root / "sentence-notes"
        notes.mkdir()
        (notes / "talo.md").write_text(
            "---\nid: talo-on-suuri\nsentence: Talo on suuri.\nguide: finnish-objects\nsummary: A sentence note.\n---\n\n# Why this form?\n\nA short explanation.\n",
            encoding="utf-8",
        )
        run_import(self.root)
        self.master("talo")

        before = next(sentence for sentence in build_sentence_break(self.content, self.progress, limit=10, rng=random.Random(1)) if sentence["finnish"] == "Talo on suuri.")
        self.assertEqual(before["sentence_notes"], [])

        self.assertTrue(mark_grammar_guide_seen(self.content, self.progress, "finnish-objects"))
        after = next(sentence for sentence in build_sentence_break(self.content, self.progress, limit=10, rng=random.Random(1)) if sentence["finnish"] == "Talo on suuri.")
        self.assertEqual(after["sentence_notes"], [{
            "key": "talo-on-suuri", "guide_key": "finnish-objects", "title": "Why this form?",
            "summary": "A sentence note.", "details_markdown": "A short explanation.",
        }])

if __name__ == "__main__":
    unittest.main()
