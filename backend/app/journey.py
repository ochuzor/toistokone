from __future__ import annotations

from dataclasses import dataclass
from typing import Collection, Mapping


DEFAULT_GRAMMAR_THRESHOLDS = (20, 50, 100, 180, 300)
MINIMUM_COMPATIBLE_WORDS = 5


@dataclass(frozen=True)
class GrammarFamily:
    key: str
    form_keys: frozenset[str]


@dataclass(frozen=True)
class GrammarWave:
    threshold: int
    families: tuple[GrammarFamily, ...]


@dataclass(frozen=True)
class JourneyFrontier:
    reached_wave_count: int
    available_family_keys: frozenset[str]
    available_form_keys: frozenset[str]


def _keys(*keys: str) -> frozenset[str]:
    return frozenset(keys)


GRAMMAR_WAVE_FAMILIES = (
    (
        GrammarFamily("nominal-core", _keys(
            "nominal:genitive", "nominal:partitive", "nominal:nominative-plural", "nominal:accusative",
            "nominal-plural:nominative", "nominal-plural:genitive", "nominal-plural:partitive", "nominal-plural:accusative",
        )),
        GrammarFamily("verb-present-singular", _keys("verb:present-1sg", "verb:present-2sg", "verb:present-3sg")),
        GrammarFamily("verb-negative-present-singular", _keys("verb:negative-present-1sg", "verb:negative-present-2sg", "verb:negative-present-3sg")),
    ),
    (
        GrammarFamily("nominal-inner-local", _keys("nominal:inessive", "nominal:elative", "nominal:illative")),
        GrammarFamily("verb-past-singular", _keys("verb:past-1sg", "verb:past-2sg", "verb:past-3sg")),
        GrammarFamily("verb-present-plural", _keys("verb:present-1pl", "verb:present-2pl", "verb:present-3pl")),
        GrammarFamily("verb-negative-present-plural", _keys("verb:negative-present-1pl", "verb:negative-present-2pl", "verb:negative-present-3pl")),
        GrammarFamily("adjective-comparative", _keys("adjective:comparative")),
    ),
    (
        GrammarFamily("nominal-outer-local", _keys("nominal:adessive", "nominal:ablative", "nominal:allative")),
        GrammarFamily("nominal-essive", _keys("nominal:essive")),
        GrammarFamily("nominal-translative", _keys("nominal:translative")),
        GrammarFamily("verb-past-plural", _keys("verb:past-1pl", "verb:past-2pl", "verb:past-3pl")),
        GrammarFamily("verb-negative-past-singular", _keys("verb:negative-past-1sg", "verb:negative-past-2sg", "verb:negative-past-3sg")),
        GrammarFamily("verb-conditional-singular", _keys("verb:conditional-1sg", "verb:conditional-2sg", "verb:conditional-3sg")),
        GrammarFamily("adjective-superlative", _keys("adjective:superlative")),
    ),
    (
        GrammarFamily("nominal-plural-genitive-partitive", _keys("nominal:genitive-plural", "nominal:partitive-plural")),
        GrammarFamily("nominal-plural-inner-local", _keys("nominal:inessive-plural", "nominal:elative-plural", "nominal:illative-plural")),
        GrammarFamily("verb-conditional-plural", _keys("verb:conditional-1pl", "verb:conditional-2pl", "verb:conditional-3pl")),
        GrammarFamily("verb-negative-past-plural", _keys("verb:negative-past-1pl", "verb:negative-past-2pl", "verb:negative-past-3pl")),
        GrammarFamily("verb-present-passive", _keys("verb:present-passive")),
    ),
    (
        GrammarFamily("nominal-plural-outer-local", _keys("nominal:adessive-plural", "nominal:ablative-plural", "nominal:allative-plural")),
    ),
)

GRAMMAR_FAMILY_LABELS = {
    "nominal-core": "Core noun forms",
    "verb-present-singular": "Present-tense singular verbs",
    "verb-negative-present-singular": "Present-tense negative verbs",
    "nominal-inner-local": "Inner local cases",
    "verb-past-singular": "Past-tense singular verbs",
    "verb-present-plural": "Present-tense plural verbs",
    "verb-negative-present-plural": "Present-tense plural negative verbs",
    "adjective-comparative": "Comparative adjectives",
    "nominal-outer-local": "Outer local cases",
    "nominal-essive": "Essive forms",
    "nominal-translative": "Translative forms",
    "verb-past-plural": "Past-tense plural verbs",
    "verb-negative-past-singular": "Past-tense negative singular verbs",
    "verb-conditional-singular": "Conditional singular verbs",
    "adjective-superlative": "Superlative adjectives",
    "nominal-plural-genitive-partitive": "Plural genitive and partitive",
    "nominal-plural-inner-local": "Plural inner local cases",
    "verb-conditional-plural": "Conditional plural verbs",
    "verb-negative-past-plural": "Past-tense negative plural verbs",
    "verb-present-passive": "Present passive verbs",
    "nominal-plural-outer-local": "Plural outer local cases",
}


def grammar_family_label(key: str) -> str:
    return GRAMMAR_FAMILY_LABELS.get(key, key.replace("-", " ").title())


def grammar_waves(thresholds: Collection[int] = DEFAULT_GRAMMAR_THRESHOLDS) -> tuple[GrammarWave, ...]:
    values = tuple(thresholds)
    if not 1 <= len(values) <= len(GRAMMAR_WAVE_FAMILIES):
        raise ValueError("grammar thresholds must define between one and five waves")
    if any(value <= 0 for value in values) or any(previous >= current for previous, current in zip(values, values[1:])):
        raise ValueError("grammar thresholds must be positive and strictly increasing")
    return tuple(GrammarWave(threshold, GRAMMAR_WAVE_FAMILIES[index]) for index, threshold in enumerate(values))


def calculate_frontier(
    thresholds: Collection[int],
    released_words: Collection[str],
    score_two_words: Collection[str],
    form_keys_by_word: Mapping[str, Collection[str]],
) -> JourneyFrontier:
    waves = grammar_waves(thresholds)
    released = frozenset(released_words)
    qualified_words = released.intersection(score_two_words)
    reached_wave_count = sum(len(qualified_words) >= wave.threshold for wave in waves)
    available_families: set[str] = set()
    available_form_keys: set[str] = set()
    for wave in waves[:reached_wave_count]:
        for family in wave.families:
            compatible_words = sum(bool(family.form_keys.intersection(form_keys_by_word.get(word, ()))) for word in qualified_words)
            if compatible_words >= MINIMUM_COMPATIBLE_WORDS:
                available_families.add(family.key)
                available_form_keys.update(family.form_keys)
    return JourneyFrontier(reached_wave_count, frozenset(available_families), frozenset(available_form_keys))
