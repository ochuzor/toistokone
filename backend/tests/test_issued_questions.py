from __future__ import annotations

import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.app.db import answer_issued_question, clear_issued_questions, get_path_base_introduction_batch_count, get_path_form_introduction_next_slot_kind, initialize_progress_database, issue_questions, record_form_introduction_batch, record_path_base_introduction_batch, record_path_form_introduction_slot, set_current_user_id
from backend.sqlite import open_connection


class IssuedQuestionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        self.progress_path = Path(self.temporary_directory.name) / "progress.sqlite"
        initialize_progress_database(self.progress_path)
        self.question = {
            "question_id": "question-1",
            "card": {"type": "vocabulary", "base_word": "talo", "target_form": ""},
            "score": 0,
            "prompt": "talo",
            "hint": None,
            "english_translations": ["house"],
            "options": [{"id": "correct", "text": "house"}, {"id": "wrong", "text": "car"}],
            "correct_option_id": "correct",
            "grammar_guides": [],
            "learning_landmarks": [],
        }

    def test_path_base_introduction_cadence_is_scoped_to_user_path_and_set(self) -> None:
        self.assertEqual(get_path_base_introduction_batch_count(self.progress_path, "path", "first"), 0)
        record_path_base_introduction_batch(self.progress_path, "path", "first")
        record_path_base_introduction_batch(self.progress_path, "path", "first")
        self.assertEqual(get_path_base_introduction_batch_count(self.progress_path, "path", "first"), 2)
        self.assertEqual(get_path_base_introduction_batch_count(self.progress_path, "path", "second"), 0)
        user_token = set_current_user_id(2)
        try:
            self.assertEqual(get_path_base_introduction_batch_count(self.progress_path, "path", "first"), 0)
        finally:
            set_current_user_id(None, user_token)

    def test_path_form_introduction_cadence_is_scoped_to_user_path_and_set(self) -> None:
        self.assertEqual(get_path_form_introduction_next_slot_kind(self.progress_path, "path", "first"), "current")
        record_path_form_introduction_slot(self.progress_path, "path", "first", "overdue")
        self.assertEqual(get_path_form_introduction_next_slot_kind(self.progress_path, "path", "first"), "overdue")
        self.assertEqual(get_path_form_introduction_next_slot_kind(self.progress_path, "path", "second"), "current")
        user_token = set_current_user_id(2)
        try:
            self.assertEqual(get_path_form_introduction_next_slot_kind(self.progress_path, "path", "first"), "current")
        finally:
            set_current_user_id(None, user_token)

    def tearDown(self) -> None:
        self.temporary_directory.cleanup()

    def test_issued_payload_excludes_answer_but_submission_returns_it(self) -> None:
        issued = issue_questions(self.progress_path, [self.question])
        self.assertNotIn("correct_option_id", issued[0])
        self.assertIn("expires_at", issued[0])

        result = answer_issued_question(self.progress_path, "question-1", "wrong", "attempt-1", 0)
        self.assertEqual(result, {"correct": False, "score_before": 0, "score_after": 0, "correct_option_id": "correct"})
        self.assertEqual(
            answer_issued_question(self.progress_path, "question-1", "wrong", "attempt-1", 0),
            result,
        )

    def test_question_cannot_be_answered_twice_or_after_expiry(self) -> None:
        issue_questions(self.progress_path, [self.question])
        answer_issued_question(self.progress_path, "question-1", "correct", "attempt-1", 0)
        with self.assertRaisesRegex(ValueError, "already been answered"):
            answer_issued_question(self.progress_path, "question-1", "wrong", "attempt-2", 0)

        issue_questions(self.progress_path, [{**self.question, "question_id": "expired-question"}])
        with open_connection(self.progress_path) as connection:
            connection.execute(
                "UPDATE issued_questions SET expires_at = ? WHERE question_id = ?",
                ((datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat(), "expired-question"),
            )
        with self.assertRaisesRegex(ValueError, "expired"):
            answer_issued_question(self.progress_path, "expired-question", "correct", "attempt-2", 0)

    def test_logout_cleanup_removes_issued_questions(self) -> None:
        issue_questions(self.progress_path, [self.question])
        clear_issued_questions(self.progress_path)
        with self.assertRaisesRegex(LookupError, "unavailable"):
            answer_issued_question(self.progress_path, "question-1", "correct", "attempt-1", 0)

    def test_form_introduction_waiting_state_advances_after_issued_batches(self) -> None:
        eligible = {("olla", "verb:present-3sg"), ("talo", "nominal:partitive")}

        record_form_introduction_batch(self.progress_path, eligible, {("olla", "verb:present-3sg")})
        record_form_introduction_batch(self.progress_path, eligible, set())
        record_form_introduction_batch(self.progress_path, eligible, set())

        with open_connection(self.progress_path) as connection:
            rows = connection.execute(
                """SELECT base_word, available_batch_count, introduced_at IS NOT NULL
                   FROM form_introduction_progress ORDER BY base_word"""
            ).fetchall()
        self.assertEqual(rows, [("olla", 0, 1), ("talo", 3, 0)])

    def test_form_introduction_waiting_state_resets_when_form_is_not_eligible(self) -> None:
        key = ("talo", "nominal:partitive")
        record_form_introduction_batch(self.progress_path, {key}, set())
        record_form_introduction_batch(self.progress_path, set(), set())
        record_form_introduction_batch(self.progress_path, {key}, set())

        with open_connection(self.progress_path) as connection:
            count = connection.execute(
                """SELECT available_batch_count FROM form_introduction_progress
                   WHERE base_word = ? AND target_form = ?""",
                key,
            ).fetchone()
        self.assertEqual(count, (1,))

    def test_form_introduction_waiting_state_is_user_scoped(self) -> None:
        key = ("talo", "nominal:partitive")
        record_form_introduction_batch(self.progress_path, {key}, set())
        token = set_current_user_id(2)
        try:
            record_form_introduction_batch(self.progress_path, {key}, set())
            record_form_introduction_batch(self.progress_path, {key}, set())
        finally:
            set_current_user_id(None, token)

        with open_connection(self.progress_path) as connection:
            rows = connection.execute(
                """SELECT user_id, available_batch_count FROM form_introduction_progress
                   WHERE base_word = ? AND target_form = ? ORDER BY user_id""",
                key,
            ).fetchall()
        self.assertEqual(rows, [(1, 1), (2, 2)])
