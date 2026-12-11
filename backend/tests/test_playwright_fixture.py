from __future__ import annotations

import random
import tempfile
import unittest
from pathlib import Path

from backend.app.auth import authenticate
from backend.app.db import get_word_graph_node
from backend.app.quiz import build_batch_plan
from backend.playwright_fixture import TEST_PASSWORD, TEST_USERNAME, build_fixture


class PlaywrightFixtureTests(unittest.TestCase):
    def test_fixture_creates_an_authenticated_contextual_practice_environment(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            fixture = build_fixture(Path(directory) / "fixture")

            self.assertTrue(fixture.content_database.exists())
            self.assertTrue(fixture.user_database.exists())
            self.assertIsNotNone(authenticate(fixture.user_database, TEST_USERNAME, TEST_PASSWORD))

            questions = build_batch_plan(
                fixture.content_database, fixture.user_database, batch_size=20, rng=random.Random(0)
            ).questions
            contextual = next(question for question in questions if question["card"] == {
                "type": "word_form", "base_word": "talo", "target_form": "nominal:genitive"
            })
            self.assertEqual(contextual["prompt"], "____ ovi on auki.")
            self.assertIsNone(contextual["hint"])
            self.assertEqual(contextual["english_translations"], ["The door of the house is open."])
            self.assertEqual(
                get_word_graph_node(fixture.content_database, "talo"),
                {"finnish": "talo", "children": [
                    {"finnish": "talossa", "meanings": [], "navigable": True},
                    {"finnish": "taloon", "meanings": [], "navigable": False},
                ]},
            )
