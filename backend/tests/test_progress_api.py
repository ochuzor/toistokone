from __future__ import annotations

import tempfile
import unittest
import json
import sqlite3
from types import SimpleNamespace
from pathlib import Path

from fastapi import HTTPException

from backend.app.config import Settings
from backend.app.auth import User
from backend.app.db import initialize_progress_database, issue_questions, list_vocabulary, record_answer, record_form_introduction_batch
from backend.app.main import acknowledge_grammar_guide, active_learning_path, active_learning_set, add_focus_word, answer, app, content_version, continue_learning_path, delete_focus_word, focus_words, grammar_guide, learning_journey, learning_path_detail, learning_paths, learning_set_detail, learning_sets, quiz_batch, recommendations, reset, sentence_break, stats, vocabulary, word_graph
from backend.app.models import ActiveLearningPathRequest, ActiveLearningSetRequest, AnswerRequest, CardReference, FocusWordRequest, ResetRequest
from backend.pipeline import run_import
from backend.tests.kaikki_fixture import write_kaikki
from backend.sqlite import open_connection


class ProgressApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        root = Path(self.temporary_directory.name)
        self.root = root
        (root / "sentences").mkdir()
        (root / "frequency").mkdir()
        write_kaikki(root)
        (root / "frequency" / "fi_50k.txt").write_text("suuri 100\ntalo 90\n", encoding="utf-8")
        (root / "dictionary.txt").write_text("talo - house\n", encoding="utf-8")
        (root / "sentences" / "lesson.txt").write_text("Talo on suuri. - The house is big.\n", encoding="utf-8")
        run_import(root)
        self.settings = Settings(
            quiz_batch_size=20,
            card_score_cooldown_minutes=15,
            content_db_path=root / "data" / "content.sqlite",
            user_db_path=root / "data" / "users.sqlite",
        )
        initialize_progress_database(self.settings.user_db_path)
        app.state.settings = self.settings

    def issue_vocabulary_question(self, question_id: str = "question-1") -> None:
        issue_questions(
            self.settings.progress_db_path,
            [{
                "question_id": question_id,
                "card": {"type": "vocabulary", "base_word": "talo", "target_form": ""},
                "score": 0,
                "prompt": "talo",
                "hint": None,
                "english_translations": ["house"],
                "options": [{"id": "a", "text": "house"}, {"id": "wrong", "text": "wrong"}],
                "correct_option_id": "a",
                "grammar_guides": [],
                "learning_landmarks": [],
            }],
        )

    def test_learning_journey_route_reports_free_practice(self) -> None:
        journey = learning_journey()

        self.assertEqual(journey.mode, "free_practice")
        self.assertEqual(journey.mode_label, "Free practice")
        self.assertEqual(journey.base_words.total, 1)
        self.assertEqual(journey.next_threshold, 20)

    @staticmethod
    def admin_request():
        return SimpleNamespace(state=SimpleNamespace(user=User(1, "admin", is_admin=True)))

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_answer_reset_and_stats_routes(self) -> None:
        self.issue_vocabulary_question()
        payload = {
            "attempt_id": "attempt-1",
            "question_id": "question-1",
            "selected_option_id": "a",
        }
        result = answer(AnswerRequest(**payload))
        self.assertEqual(result.model_dump(), {"correct": True, "score_before": 0, "score_after": 1, "mastered": False, "correct_option_id": "a"})

        self.issue_vocabulary_question("question-2")
        cooldown_attempt = answer(AnswerRequest(**{**payload, "question_id": "question-2", "attempt_id": "attempt-2"}))
        self.assertEqual(cooldown_attempt.model_dump(), {"correct": True, "score_before": 1, "score_after": 1, "mastered": False, "correct_option_id": "a"})

        retry = answer(AnswerRequest(**payload))
        self.assertEqual(retry.model_dump(), result.model_dump())

        response = stats("Europe/Helsinki")
        self.assertEqual(len(response.activity.days), 14)
        self.assertEqual(
            reset(ResetRequest(card={"type": "vocabulary", "base_word": "talo", "target_form": ""})).model_dump(),
            {"score": 0},
        )

    def test_rejects_unissued_question(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            answer(
                AnswerRequest(
                    attempt_id="missing-card",
                    question_id="missing-question",
                    selected_option_id="a",
                )
            )
        self.assertEqual(raised.exception.status_code, 404)

    def test_grammar_guide_is_seen_without_changing_card_progress(self) -> None:
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "allative.md").write_text(
            "---\nid: nominal-allative\nform: nominal:allative\nsummary: Direction or a recipient.\n"
            "example: Kirja pöydälle. | A book onto the table.\n"
            "example: Anna se opettajalle. | Give it to the teacher.\n---\n\n# Allatiivi\n\nMore detail.\n",
            encoding="utf-8",
        )
        run_import(self.root)
        before = grammar_guide("nominal-allative")
        self.assertFalse(before.seen)
        self.assertEqual(before.kind, "form")
        self.assertEqual(before.target_forms, ["nominal:allative"])
        self.assertTrue(acknowledge_grammar_guide("nominal-allative").seen)
        self.assertTrue(grammar_guide("nominal-allative").seen)
        with open_connection(self.settings.progress_db_path) as database:
            self.assertEqual(database.execute("SELECT COUNT(*) FROM card_progress").fetchone()[0], 0)

    def test_awareness_guide_returns_all_triggers_and_tracks_one_seen_state(self) -> None:
        directory = self.root / "grammar-guides"
        directory.mkdir()
        (directory / "question-particle.md").write_text(
            "---\nid: question-particle\nkind: awareness\n"
            "triggers: verb:present-1sg, verb:present-2sg, verb:present-3sg\n"
            "summary: Make a yes/no question.\n"
            "example: Haluatko kahvia? | Do you want coffee?\n"
            "example: Onko tämä hyvä? | Is this good?\n---\n\n# Question particle\n\nMore detail.\n",
            encoding="utf-8",
        )
        run_import(self.root)
        guide = grammar_guide("question-particle")
        self.assertEqual(guide.kind, "awareness")
        self.assertEqual(guide.target_forms, ["verb:present-1sg", "verb:present-2sg", "verb:present-3sg"])
        self.assertFalse(guide.seen)
        self.assertTrue(acknowledge_grammar_guide("question-particle").seen)
        self.assertTrue(grammar_guide("question-particle").seen)

    def test_stats_rejects_unknown_timezone(self) -> None:
        with self.assertRaises(HTTPException) as raised:
            stats("Not/A-Timezone")
        self.assertEqual(raised.exception.status_code, 422)

    def test_quiz_batch_route_issues_current_content_questions(self) -> None:
        batch = quiz_batch()
        self.assertEqual(len(batch.questions), 1)
        self.assertEqual(batch.questions[0].card.base_word, "talo")
        self.assertNotIn("correct_option_id", batch.questions[0].model_dump())
        self.assertIsNotNone(batch.questions[0].expires_at)

    def test_word_graph_is_available_for_matching_quiz_cards(self) -> None:
        (self.root / "word-graph.md").write_text("talo - talossa / taloon\n", encoding="utf-8")
        run_import(self.root)

        batch = quiz_batch()
        self.assertEqual(batch.questions[0].word_graph_source, "talo")
        node = word_graph("talo")
        self.assertEqual(node.finnish, "talo")
        self.assertEqual([child.finnish for child in node.children], ["talossa", "taloon"])
        self.assertEqual(node.children[0].meanings, [])

    def test_sentence_break_route_returns_no_sentences_without_mastered_cards(self) -> None:
        response = sentence_break()
        self.assertEqual(response.kind, "sentences")
        self.assertEqual(response.sentences, [])

    def test_sentence_break_route_exposes_word_graph_segments(self) -> None:
        (self.root / "word-graph.md").write_text("talo on - suuri\n", encoding="utf-8")
        run_import(self.root)
        for attempt in range(3):
            record_answer(
                self.settings.progress_db_path,
                CardReference(type="vocabulary", base_word="talo"),
                f"master-{attempt}",
                True,
                cooldown_minutes=0,
            )

        response = sentence_break()

        self.assertEqual(response.sentences[0].graph_segments[0].model_dump(), {
            "text": "Talo on", "word_graph_source": "talo on",
        })

    def test_content_version_route_returns_pipeline_revision(self) -> None:
        response = content_version()
        self.assertRegex(response.revision, r"^[0-9a-f]{32}$")

    def test_learning_set_routes_list_select_and_clear_a_set(self) -> None:
        words = ["talo", *[f"word-{number}" for number in range(1, 10)]]
        (self.root / "dictionary.txt").write_text("".join(f"{word} - meaning\n" for word in words), encoding="utf-8")
        directory = self.root / "learning-sets"
        directory.mkdir()
        (directory / "home.md").write_text("---\nid: home\n---\n# Home life\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8")
        run_import(self.root)

        initial = learning_sets().learning_sets
        self.assertEqual(initial[0].key, "home")
        self.assertFalse(initial[0].active)
        self.assertEqual(initial[0].words.model_dump(), {"total": 10, "mastered": 0})

        self.assertEqual(active_learning_set(ActiveLearningSetRequest(set_key="home")).set_key, "home")
        self.assertTrue(learning_sets().learning_sets[0].active)
        self.assertIsNone(active_learning_set(ActiveLearningSetRequest(set_key=None)).set_key)
        self.assertFalse(learning_sets().learning_sets[0].active)

        with self.assertRaises(HTTPException) as raised:
            active_learning_set(ActiveLearningSetRequest(set_key="missing"))
        self.assertEqual(raised.exception.status_code, 404)

    def test_learning_set_detail_returns_member_progress_in_set_order(self) -> None:
        words = ["talo", *[f"word-{number}" for number in range(1, 10)]]
        (self.root / "dictionary.txt").write_text(
            "talo - house\n" + "".join(f"{word} - meaning\n" for word in words[1:]), encoding="utf-8"
        )
        directory = self.root / "learning-sets"
        directory.mkdir()
        (directory / "home.md").write_text("---\nid: home\n---\n# Home life\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8")
        run_import(self.root)
        with open_connection(self.settings.progress_db_path) as connection:
            connection.execute(
                "INSERT INTO card_progress (card_type, base_word, target_form, score) VALUES ('vocabulary', 'talo', '', 2)"
            )
            connection.execute(
                "INSERT INTO card_progress (card_type, base_word, target_form, score) VALUES ('word_form', 'talo', 'nominal:genitive', 3)"
            )

        detail = learning_set_detail("home")

        self.assertEqual(detail.title, "Home life")
        self.assertEqual([word.finnish for word in detail.words], words)
        self.assertEqual(detail.words[0].model_dump(), {
            "finnish": "talo", "meanings": ["house"], "score": 2,
            "word_forms": {"total": 0, "mastered": 0},
        })
        self.assertFalse(detail.active)
        active_learning_set(ActiveLearningSetRequest(set_key="home"))
        self.assertTrue(learning_set_detail("home").active)
        with self.assertRaises(HTTPException) as raised:
            learning_set_detail("missing")
        self.assertEqual(raised.exception.status_code, 404)

    def test_learning_set_detail_treats_forms_only_word_as_base_mastered(self) -> None:
        words = ["Tampere", *[f"word-{number}" for number in range(1, 10)]]
        (self.root / "dictionary.txt").write_text(
            "Tampere - Tampere\n" + "".join(f"{word} - meaning\n" for word in words[1:]), encoding="utf-8"
        )
        directory = self.root / "learning-sets"
        directory.mkdir()
        (directory / "places.md").write_text("---\nid: places\n---\n# Places\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8")
        run_import(self.root)

        detail = learning_set_detail("places")

        self.assertEqual(detail.words[0].finnish, "Tampere")
        self.assertEqual(detail.words[0].score, 3)

    def test_learning_set_form_progress_uses_the_active_path_curriculum(self) -> None:
        first_words = ["talo", "kivi", "kirja", "koira", "lapsi", *[f"first-{number}" for number in range(1, 6)]]
        second_words = ["talo", *[f"second-{number}" for number in range(1, 10)]]
        lexicon = self.root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl"
        with lexicon.open("a", encoding="utf-8") as source:
            for word, genitive, partitive in (("kivi", "kiven", "kiveä"), ("kirja", "kirjan", "kirjaa"), ("koira", "koiran", "koiraa"), ("lapsi", "lapsen", "lasta")):
                source.write(json.dumps({"word": word, "lang_code": "fi", "pos": "noun", "forms": [
                    {"form": word, "source": "declension", "tags": ["nominative", "singular"]},
                    {"form": genitive, "source": "declension", "tags": ["genitive", "singular"]},
                    {"form": partitive, "source": "declension", "tags": ["partitive", "singular"]},
                ]}) + "\n")
        (self.root / "dictionary.txt").write_text(
            "".join(f"{word} - meaning\n" for word in dict.fromkeys([*first_words, *second_words])),
            encoding="utf-8",
        )
        sets = self.root / "learning-sets"
        sets.mkdir()
        for key, title, words in (("first", "First set", first_words), ("second", "Second set", second_words)):
            (sets / f"{key}.md").write_text(
                f"---\nid: {key}\n---\n# {title}\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8"
            )
        paths = self.root / "learning-paths"
        paths.mkdir()
        (paths / "journey.md").write_text(
            "---\nid: journey\ngrammar-thresholds: 1\n---\n# My journey\n- first\n- second\n",
            encoding="utf-8",
        )
        run_import(self.root)
        with open_connection(self.settings.progress_db_path) as progress:
            progress.executemany(
                "INSERT INTO card_progress (card_type, base_word, target_form, score) VALUES ('vocabulary', ?, '', 3)",
                ((word,) for word in first_words[:5]),
            )
            progress.execute(
                "INSERT INTO card_progress (card_type, base_word, target_form, score) VALUES ('word_form', 'talo', 'nominal:genitive', 3)"
            )

        active_learning_path(ActiveLearningPathRequest(path_key="journey"))

        first_detail = learning_set_detail("first")
        talo = next(word for word in first_detail.words if word.finnish == "talo")
        self.assertGreater(talo.word_forms.total, 0)
        self.assertEqual(talo.word_forms.mastered, 1)
        self.assertGreater(next(item for item in learning_sets().learning_sets if item.key == "first").word_forms.total, 0)
        self.assertEqual(next(word for word in learning_set_detail("second").words if word.finnish == "talo").word_forms.total, 0)

        record_form_introduction_batch(
            self.settings.progress_db_path,
            {("talo", "nominal:genitive")},
            {("talo", "nominal:genitive")},
        )
        path_detail = learning_path_detail("journey")
        self.assertEqual(path_detail.steps[0].word_forms.introduced_total, 1)
        self.assertEqual(path_detail.steps[0].word_forms.introduced_qualified, 1)
        self.assertEqual(path_detail.steps[0].word_forms.introduced_percent, 100.0)

    def test_learning_path_unlocks_at_score_two_thresholds_and_relocks_after_regression(self) -> None:
        first_words = ["talo", *[f"first-{number}" for number in range(1, 10)]]
        second_words = ["ruoka", *[f"second-{number}" for number in range(1, 10)]]
        (self.root / "dictionary.txt").write_text(
            "talo - house\nruoka - food\n" + "".join(f"{word} - meaning\n" for word in [*first_words[1:], *second_words[1:]]),
            encoding="utf-8",
        )
        sets = self.root / "learning-sets"
        sets.mkdir()
        for key, title, words in (("first", "First set", first_words), ("second", "Second set", second_words)):
            (sets / f"{key}.md").write_text(
                f"---\nid: {key}\n---\n# {title}\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8"
            )
        paths = self.root / "learning-paths"
        paths.mkdir()
        (paths / "journey.md").write_text("---\nid: journey\n---\n# My journey\n- first\n- second\n", encoding="utf-8")
        run_import(self.root)

        initial = learning_path_detail("journey")
        self.assertEqual([step.state for step in initial.steps], ["available", "locked"])
        with open_connection(self.settings.progress_db_path) as progress:
            progress.executemany(
                "INSERT INTO card_progress (card_type, base_word, target_form, score) VALUES ('vocabulary', ?, '', 2)",
                ((word,) for word in first_words[:7]),
            )

        progressed = learning_path_detail("journey")
        self.assertEqual([step.state for step in progressed.steps], ["completed", "available"])
        self.assertEqual(progressed.steps[0].vocabulary.model_dump(), {"total": 10, "qualified": 7, "percent": 70.0})
        self.assertEqual(progressed.steps[0].word_forms.model_dump(), {"total": 0, "qualified": 0, "percent": None, "introduced_total": 0, "introduced_qualified": 0, "introduced_percent": None})
        self.assertFalse(progressed.completed)
        summary = learning_paths().learning_paths[0]
        self.assertEqual(summary.sets.model_dump(), {"total": 2, "mastered": 1})
        self.assertEqual(summary.next_step.key, "second")
        with open_connection(self.settings.progress_db_path) as progress:
            progress.execute("UPDATE card_progress SET score = 1 WHERE card_type = 'vocabulary' AND base_word = ?", (first_words[6],))

        regressed = learning_path_detail("journey")
        self.assertEqual([step.state for step in regressed.steps], ["available", "locked"])
        self.assertEqual(learning_paths().learning_paths[0].next_step.key, "first")
        with self.assertRaises(HTTPException) as raised:
            learning_path_detail("missing")
        self.assertEqual(raised.exception.status_code, 404)

    def test_active_learning_path_selects_steps_and_manual_set_selection_leaves_the_path(self) -> None:
        first_words = ["talo", *[f"first-{number}" for number in range(1, 10)]]
        second_words = ["ruoka", *[f"second-{number}" for number in range(1, 10)]]
        (self.root / "dictionary.txt").write_text(
            "talo - house\nruoka - food\n" + "".join(f"{word} - meaning\n" for word in [*first_words[1:], *second_words[1:]]),
            encoding="utf-8",
        )
        sets = self.root / "learning-sets"
        sets.mkdir()
        for key, title, words in (("first", "First set", first_words), ("second", "Second set", second_words)):
            (sets / f"{key}.md").write_text(
                f"---\nid: {key}\n---\n# {title}\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8"
            )
        paths = self.root / "learning-paths"
        paths.mkdir()
        (paths / "journey.md").write_text("---\nid: journey\n---\n# My journey\n- first\n- second\n", encoding="utf-8")
        run_import(self.root)

        started = active_learning_path(ActiveLearningPathRequest(path_key="journey"))
        self.assertEqual(started.model_dump(), {"path_key": "journey", "set_key": "first"})
        self.assertTrue(learning_path_detail("journey").active)
        self.assertTrue(learning_set_detail("first").active)
        active_learning_set(ActiveLearningSetRequest(set_key="second"))
        self.assertFalse(learning_path_detail("journey").active)

        active_learning_path(ActiveLearningPathRequest(path_key="journey"))
        with open_connection(self.settings.progress_db_path) as progress:
            progress.executemany(
                "INSERT INTO card_progress (card_type, base_word, target_form, score) VALUES ('vocabulary', ?, '', 2)",
                ((word,) for word in first_words[:7]),
            )
        self.assertEqual(continue_learning_path().model_dump(), {"path_key": "journey", "set_key": "second"})
        detail = learning_path_detail("journey")
        self.assertTrue(detail.active)
        self.assertEqual(detail.active_set_key, "second")
        self.assertTrue(learning_set_detail("second").active)
        self.assertEqual(active_learning_path(ActiveLearningPathRequest(path_key=None)).model_dump(), {"path_key": None, "set_key": None})
        self.assertFalse(learning_path_detail("journey").active)
        self.assertFalse(learning_set_detail("second").active)

        active_learning_path(ActiveLearningPathRequest(path_key="journey"))
        with open_connection(self.settings.content_db_path) as content:
            content.execute("DELETE FROM learning_paths WHERE key = 'journey'")
        self.assertFalse(learning_sets().learning_sets[0].active)

    def test_completed_path_reports_reinforcement_and_can_start_its_successor(self) -> None:
        first_words = ["talo", *[f"first-{number}" for number in range(1, 10)]]
        second_words = ["ruoka", *[f"second-{number}" for number in range(1, 10)]]
        next_words = [f"next-{number}" for number in range(1, 11)]
        (self.root / "dictionary.txt").write_text(
            "talo - house\nruoka - food\n" + "".join(f"{word} - meaning\n" for word in [*first_words[1:], *second_words[1:], *next_words]),
            encoding="utf-8",
        )
        sets = self.root / "learning-sets"
        sets.mkdir()
        for key, title, words in (("first", "First set", first_words), ("second", "Second set", second_words), ("next", "Next set", next_words)):
            (sets / f"{key}.md").write_text(
                f"---\nid: {key}\n---\n# {title}\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8"
            )
        paths = self.root / "learning-paths"
        paths.mkdir()
        (paths / "journey.md").write_text("---\nid: journey\nnext-path: next-journey\n---\n# My journey\n- first\n- second\n", encoding="utf-8")
        (paths / "next.md").write_text("---\nid: next-journey\n---\n# Next journey\n- next\n", encoding="utf-8")
        run_import(self.root)
        with open_connection(self.settings.progress_db_path) as progress:
            progress.executemany(
                "INSERT INTO card_progress (card_type, base_word, target_form, score) VALUES ('vocabulary', ?, '', 2)",
                ((word,) for word in [*first_words[:7], *second_words[:7]]),
            )

        active_learning_path(ActiveLearningPathRequest(path_key="journey"))
        detail = learning_path_detail("journey")

        self.assertTrue(detail.completed)
        self.assertTrue(detail.active)
        self.assertIsNone(detail.active_set_key)
        self.assertIsNotNone(detail.completion_summary)
        self.assertEqual(detail.completion_summary.base_words.model_dump(), {"total": 20, "qualified": 14, "percent": 70.0})
        self.assertEqual(detail.completion_summary.word_forms.model_dump(), {"total": 0, "qualified": 0, "percent": None, "introduced_total": 0, "introduced_qualified": 0, "introduced_percent": None})
        self.assertEqual(detail.completion_summary.successor.model_dump(), {"key": "next-journey", "title": "Next journey", "completed": False})

        started = active_learning_path(ActiveLearningPathRequest(path_key="next-journey"))
        self.assertEqual(started.model_dump(), {"path_key": "next-journey", "set_key": "next"})
        self.assertTrue(learning_path_detail("next-journey").active)
        self.assertFalse(learning_path_detail("journey").active)

    def test_recommendations_route_returns_contextual_words(self) -> None:
        response = recommendations(self.admin_request())
        self.assertEqual(response.recommendations[0].word, "suuri")
        with self.assertRaises(HTTPException) as raised:
            recommendations(SimpleNamespace(state=SimpleNamespace(user=User(2, "learner"))))
        self.assertEqual(raised.exception.status_code, 403)
        self.assertEqual(response.recommendations[0].examples[0].english_translations, ["The house is big."])

    def test_focus_word_routes_expose_and_remove_a_new_word_request(self) -> None:
        added = add_focus_word(FocusWordRequest(base_word="talo"))
        self.assertEqual(added.base_word, "talo")
        self.assertEqual(vocabulary("tal").vocabulary[0].focus_requested_at, added.requested_at)
        self.assertEqual(focus_words().vocabulary[0].finnish, "talo")
        self.assertEqual(delete_focus_word("talo").requested_at, added.requested_at)

        self.issue_vocabulary_question()
        answer(AnswerRequest(attempt_id="practice-talo", question_id="question-1", selected_option_id="a"))
        with self.assertRaises(HTTPException) as raised:
            add_focus_word(FocusWordRequest(base_word="talo"))
        self.assertEqual(raised.exception.status_code, 409)

    def test_forms_only_entries_are_hidden_from_vocabulary_and_focus_requests(self) -> None:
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
        (self.root / "dictionary.txt").write_text("talo - house\nHelsinki - Helsinki\n", encoding="utf-8")
        run_import(self.root)

        self.assertEqual([entry["finnish"] for entry in list_vocabulary(self.settings.content_db_path, self.settings.progress_db_path)], ["talo"])
        with self.assertRaises(HTTPException) as raised:
            add_focus_word(FocusWordRequest(base_word="Helsinki"))
        self.assertEqual(raised.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
