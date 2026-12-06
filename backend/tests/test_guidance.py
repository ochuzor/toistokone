from __future__ import annotations

import unittest

from backend.app.guidance import card_guidance, reading_break_guidance, sentence_guidance, word_connection_interlude


def guide(key: str, *, kind: str = "awareness", seen: bool = False, sentence_specific: bool = False) -> dict[str, object]:
    return {"key": key, "kind": kind, "seen": seen, "sentence_specific": sentence_specific}


class CardGuidanceTests(unittest.TestCase):
    def test_landmark_precedes_form_and_awareness_guides(self) -> None:
        bundle = card_guidance(
            [guide("form", kind="form"), guide("awareness")],
            [{"key": "note"}], [{"key": "landmark", "seen": False}], 0,
        )

        self.assertEqual(bundle["automatic"], [
            {"source": "landmark", "key": "landmark"},
            {"source": "guide", "key": "form"},
            {"source": "guide", "key": "awareness"},
        ])
        self.assertEqual(bundle["on_demand"], [
            {"source": "guide", "key": "form"},
            {"source": "guide", "key": "awareness"},
            {"source": "note", "key": "note"},
        ])

    def test_mastered_cards_keep_form_and_sentence_specific_guides_automatic(self) -> None:
        bundle = card_guidance(
            [guide("form", kind="form"), guide("ordinary"), guide("context", sentence_specific=True)],
            [], [], 3,
        )

        self.assertEqual(bundle["automatic"], [
            {"source": "guide", "key": "form"},
            {"source": "guide", "key": "context"},
        ])

    def test_seen_items_do_not_interrupt_but_remain_available_on_demand(self) -> None:
        bundle = card_guidance([guide("seen", seen=True)], [{"key": "note"}], [{"key": "old", "seen": True}], 0)

        self.assertEqual(bundle["automatic"], [])
        self.assertEqual(bundle["on_demand"], [
            {"source": "guide", "key": "seen"}, {"source": "note", "key": "note"},
        ])
        self.assertEqual(bundle["landmark_reminders"], [{"source": "landmark", "key": "old"}])


class ReadingGuidanceTests(unittest.TestCase):
    def test_sentence_notes_never_interrupt_and_reading_guides_are_deduplicated(self) -> None:
        sentence = sentence_guidance([guide("spoken")], [{"key": "note"}])
        bundle = reading_break_guidance([
            {"grammar_guides": [guide("spoken"), guide("seen", seen=True)]},
            {"grammar_guides": [guide("spoken"), guide("other")]},
        ])

        self.assertEqual(sentence["automatic"], [])
        self.assertEqual(sentence["on_demand"], [
            {"source": "guide", "key": "spoken"}, {"source": "note", "key": "note"},
        ])
        self.assertEqual(bundle["automatic"], [
            {"source": "guide", "key": "spoken"}, {"source": "guide", "key": "other"},
        ])


class WordConnectionGuidanceTests(unittest.TestCase):
    def test_prefers_unseen_then_least_recently_prompted_connection(self) -> None:
        selected = word_connection_interlude([
            {"key": "seen", "last_prompted_attempt_count": 20, "last_prompted_at": "2026-01-01"},
            {"key": "unseen-b", "last_prompted_attempt_count": None, "last_prompted_at": None},
            {"key": "unseen-a", "last_prompted_attempt_count": None, "last_prompted_at": None},
        ])

        self.assertEqual(selected["key"], "unseen-a")
