from __future__ import annotations

import unittest

from backend.app.journey import DEFAULT_GRAMMAR_THRESHOLDS, calculate_frontier, grammar_waves


class JourneyTests(unittest.TestCase):
    def test_default_waves_reach_each_threshold_boundary(self) -> None:
        words = {f"word-{number}" for number in range(1, 301)}
        forms = {word: {"nominal:genitive"} for word in words}

        self.assertEqual(calculate_frontier(DEFAULT_GRAMMAR_THRESHOLDS, words, set(list(words)[:19]), forms).reached_wave_count, 0)
        self.assertEqual(calculate_frontier(DEFAULT_GRAMMAR_THRESHOLDS, words, set(list(words)[:20]), forms).reached_wave_count, 1)
        self.assertEqual(calculate_frontier(DEFAULT_GRAMMAR_THRESHOLDS, words, set(list(words)[:50]), forms).reached_wave_count, 2)
        self.assertEqual(calculate_frontier(DEFAULT_GRAMMAR_THRESHOLDS, words, words, forms).reached_wave_count, 5)

    def test_frontier_requires_five_compatible_score_two_words_per_family(self) -> None:
        words = {f"word-{number}" for number in range(1, 21)}
        sparse_forms = {
            word: {"nominal:genitive"} if word in set(sorted(words)[:4]) else set()
            for word in words
        }
        full_forms = {word: {"nominal:genitive"} for word in words}

        frontier = calculate_frontier((20,), words, words, sparse_forms)
        self.assertNotIn("nominal-core", frontier.available_family_keys)

        frontier = calculate_frontier((20,), words, words, full_forms)
        self.assertIn("nominal-core", frontier.available_family_keys)
        self.assertIn("nominal:genitive", frontier.available_form_keys)
        self.assertNotIn("verb-present-singular", frontier.available_family_keys)

    def test_negative_past_families_open_after_their_affirmative_past_waves(self) -> None:
        words = {f"word-{number}" for number in range(1, 301)}
        forms = {
            word: {
                "verb:negative-past-1sg", "verb:negative-past-2sg", "verb:negative-past-3sg",
                "verb:negative-past-1pl", "verb:negative-past-2pl", "verb:negative-past-3pl",
            }
            for word in words
        }

        before = calculate_frontier(DEFAULT_GRAMMAR_THRESHOLDS, words, set(list(words)[:50]), forms)
        singular = calculate_frontier(DEFAULT_GRAMMAR_THRESHOLDS, words, set(list(words)[:100]), forms)
        plural = calculate_frontier(DEFAULT_GRAMMAR_THRESHOLDS, words, set(list(words)[:180]), forms)

        self.assertNotIn("verb-negative-past-singular", before.available_family_keys)
        self.assertIn("verb-negative-past-singular", singular.available_family_keys)
        self.assertNotIn("verb-negative-past-plural", singular.available_family_keys)
        self.assertIn("verb-negative-past-plural", plural.available_family_keys)

    def test_custom_thresholds_cap_the_profile(self) -> None:
        waves = grammar_waves((15, 40, 80))

        self.assertEqual([wave.threshold for wave in waves], [15, 40, 80])
        self.assertEqual(calculate_frontier((15, 40, 80), {str(number) for number in range(100)}, {str(number) for number in range(100)}, {}).reached_wave_count, 3)

    def test_invalid_thresholds_are_rejected(self) -> None:
        for thresholds in ((), (20, 20), (0,), (20, 10), (1, 2, 3, 4, 5, 6)):
            with self.assertRaises(ValueError):
                grammar_waves(thresholds)
