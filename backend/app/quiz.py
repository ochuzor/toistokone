from __future__ import annotations

import json
import math
import random
import sqlite3
import uuid
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from .db import consume_focus_words, get_active_path_journey
from .sentences import blank_form, matches_form, tokens


T = TypeVar("T")


@dataclass(frozen=True)
class Candidate:
    card_type: str
    base_word: str
    target_form: str
    score: int
    last_practiced_at: str | None
    frequency_rank: int | None = None
    contextual_breadth: int = 0
    supporting_sentence_count: int = 0
    related_families: frozenset[str] = frozenset()
    reinforcement_quality: int = 0
    chain_families: frozenset[str] = frozenset()
    focus_requested_at: str | None = None
    in_active_learning_set: bool = False


@dataclass(frozen=True)
class FormCard:
    card_key: str
    form: str
    profile: str
    prompt_label: str


VERB_FORM_STAGES = (
    frozenset({"verb:present-1sg", "verb:present-2sg", "verb:present-3sg"}),
    frozenset({"verb:negative-present-1sg", "verb:negative-present-2sg", "verb:negative-present-3sg"}),
    frozenset({"verb:past-1sg", "verb:past-2sg", "verb:past-3sg"}),
    frozenset({"verb:present-1pl", "verb:present-2pl", "verb:present-3pl"}),
    frozenset({"verb:negative-present-1pl", "verb:negative-present-2pl", "verb:negative-present-3pl"}),
    frozenset({"verb:past-1pl", "verb:past-2pl", "verb:past-3pl"}),
    frozenset({"verb:conditional-1sg", "verb:conditional-2sg", "verb:conditional-3sg"}),
    frozenset({"verb:conditional-1pl", "verb:conditional-2pl", "verb:conditional-3pl"}),
    frozenset({"verb:present-passive"}),
)
ADJECTIVE_COMPARISON_STAGES = (frozenset({"adjective:comparative"}), frozenset({"adjective:superlative"}))
NOMINAL_FORM_STAGES = (
    frozenset({"nominal:genitive", "nominal:partitive", "nominal:nominative-plural", "nominal:accusative"}),
    frozenset({"nominal:inessive", "nominal:elative", "nominal:illative"}),
    frozenset({"nominal:adessive", "nominal:ablative", "nominal:allative"}),
    frozenset({"nominal:essive"}),
    frozenset({"nominal:translative"}),
    frozenset({"nominal:genitive-plural", "nominal:partitive-plural"}),
    frozenset({"nominal:inessive-plural", "nominal:elative-plural", "nominal:illative-plural"}),
    frozenset({"nominal:adessive-plural", "nominal:ablative-plural", "nominal:allative-plural"}),
)
NOMINAL_PLURAL_FORM_STAGES = (
    frozenset({"nominal-plural:nominative", "nominal-plural:genitive", "nominal-plural:partitive", "nominal-plural:accusative"}),
    frozenset({"nominal-plural:inessive", "nominal-plural:elative", "nominal-plural:illative"}),
    frozenset({"nominal-plural:adessive", "nominal-plural:ablative", "nominal-plural:allative"}),
)
STAGE_MASTERY_THRESHOLD = 2


def select_candidates(candidates: list[Candidate], batch_size: int, rng: random.Random) -> list[Candidate]:
    """Apply the PRD's non-backfilling 70/30/up-to-five-new selection rule."""
    def take(items: list[Candidate], limit: int, *, prioritize_new_cards: bool = False) -> list[Candidate]:
        shuffled = list(items)
        rng.shuffle(shuffled)
        shuffled.sort(key=lambda card: (card.last_practiced_at is not None, card.last_practiced_at or ""))
        selected = shuffled[:limit]
        if not prioritize_new_cards:
            return selected
        vocabulary_positions = [index for index, card in enumerate(selected) if card.card_type == "vocabulary" and card.last_practiced_at is None]
        form_positions = [index for index, card in enumerate(selected) if card.card_type == "word_form" and card.last_practiced_at is None]
        ranked_vocabulary = _select_diverse_new_vocabulary(
            [card for card in shuffled if card.card_type == "vocabulary" and card.last_practiced_at is None],
            len(vocabulary_positions),
        )
        ranked_forms = _select_new_forms(
            [card for card in shuffled if card.card_type == "word_form" and card.last_practiced_at is None],
            len(form_positions),
            rng,
        )
        for index, card in zip(vocabulary_positions, ranked_vocabulary):
            selected[index] = card
        for index, card in zip(form_positions, ranked_forms):
            selected[index] = card
        return selected

    quota_12 = math.floor(0.7 * batch_size)
    quota_3 = batch_size - quota_12
    selected = take([card for card in candidates if card.score in (1, 2)], quota_12)
    selected.extend(take([card for card in candidates if card.score == 3], quota_3))
    if len(selected) < batch_size:
        selected.extend(take([card for card in candidates if card.score == 0], min(5, batch_size - len(selected)), prioritize_new_cards=True))
    rng.shuffle(selected)
    return selected


def _frequency_band(rank: int | None) -> int:
    if rank is None:
        return 4
    if rank <= 100:
        return 0
    if rank <= 500:
        return 1
    if rank <= 2_000:
        return 2
    return 3


def _new_vocabulary_key(card: Candidate, selected_families: frozenset[str]) -> tuple[int, int, int, int, int, int]:
    return (
        _frequency_band(card.frequency_rank),
        -card.contextual_breadth,
        -card.reinforcement_quality,
        -card.supporting_sentence_count,
        len(card.related_families.intersection(selected_families)),
        card.frequency_rank if card.frequency_rank is not None else 0,
    )


def _select_diverse_new_vocabulary(candidates: list[Candidate], limit: int) -> list[Candidate]:
    selected: list[Candidate] = []
    remaining = list(candidates)
    represented_families: frozenset[str] = frozenset()
    chain_companion_selected = False
    while remaining and len(selected) < limit:
        focused = [candidate for candidate in remaining if candidate.focus_requested_at is not None]
        active = [candidate for candidate in remaining if candidate.in_active_learning_set]
        pool = focused or active or remaining
        card = min(
            pool,
            key=lambda candidate: candidate.focus_requested_at or "",
        ) if focused else min(pool, key=lambda candidate: _new_vocabulary_key(candidate, represented_families))
        selected.append(card)
        remaining.remove(card)
        represented_families = represented_families.union(card.related_families)
        if chain_companion_selected or focused or len(selected) == limit:
            continue
        active_remaining = [candidate for candidate in remaining if candidate.in_active_learning_set]
        companions = [
            candidate for candidate in (active_remaining or remaining)
            if candidate.base_word in card.chain_families
            and _frequency_band(candidate.frequency_rank) == _frequency_band(card.frequency_rank)
        ]
        if not companions:
            continue
        companion = min(companions, key=lambda candidate: _new_vocabulary_key(candidate, represented_families))
        selected.append(companion)
        remaining.remove(companion)
        represented_families = represented_families.union(companion.related_families)
        chain_companion_selected = True
    return selected


def _select_new_forms(candidates: list[Candidate], limit: int, rng: random.Random) -> list[Candidate]:
    """Select common unpractised forms first while retaining randomized equal ranks."""
    shuffled = list(candidates)
    rng.shuffle(shuffled)
    shuffled.sort(key=lambda candidate: (not candidate.in_active_learning_set, candidate.frequency_rank is None, candidate.frequency_rank or 0))
    return shuffled[:limit]


def _profile_options(cards: list[FormCard], profile: str) -> list[str]:
    return list(dict.fromkeys(card.form for card in cards if card.profile == profile))


def _unlocked_verb_cards(cards: list[FormCard], progress: dict[str, tuple[int, str | None]]) -> list[FormCard]:
    """Keep previously introduced cards available and stage new verb forms."""
    unlocked_keys = {card_key for card_key, (_, practiced_at) in progress.items() if practiced_at is not None}
    for stage in VERB_FORM_STAGES:
        stage_cards = [card for card in cards if card.card_key in stage]
        if not stage_cards:
            continue
        unlocked_keys.update(card.card_key for card in stage_cards)
        unlocked_cards = [card for card in cards if card.card_key in unlocked_keys]
        if len(_profile_options(unlocked_cards, "verb")) < 2:
            continue
        mastered_count = sum(progress.get(card.card_key, (0, None))[0] == 3 for card in stage_cards)
        if mastered_count < min(STAGE_MASTERY_THRESHOLD, len(stage_cards)):
            break
    return [card for card in cards if card.card_key in unlocked_keys]


def _unlocked_nominal_cards(cards: list[FormCard], progress: dict[str, tuple[int, str | None]]) -> list[FormCard]:
    """Keep previously introduced cards available and stage new nominal forms."""
    unlocked_keys = {card_key for card_key, (_, practiced_at) in progress.items() if practiced_at is not None}
    for profile, stages in (("nominal", NOMINAL_FORM_STAGES), ("nominal-plural", NOMINAL_PLURAL_FORM_STAGES)):
        profile_cards = [card for card in cards if card.profile == profile]
        for stage in stages:
            stage_cards = [card for card in profile_cards if card.card_key in stage]
            if not stage_cards:
                continue
            unlocked_keys.update(card.card_key for card in stage_cards)
            unlocked_profile_cards = [card for card in profile_cards if card.card_key in unlocked_keys]
            if len(_profile_options(unlocked_profile_cards, profile)) < 2:
                continue
            mastered_count = sum(progress.get(card.card_key, (0, None))[0] == 3 for card in stage_cards)
            threshold = min(STAGE_MASTERY_THRESHOLD, len(stage_cards))
            if mastered_count < threshold:
                break
    return [card for card in cards if card.card_key in unlocked_keys]


def _unlocked_adjective_comparison_cards(cards: list[FormCard], progress: dict[str, tuple[int, str | None]], base_word: str) -> list[FormCard]:
    unlocked_keys = {card_key for card_key, (_, practiced_at) in progress.items() if practiced_at is not None}
    for stage in ADJECTIVE_COMPARISON_STAGES:
        stage_cards = [card for card in cards if card.card_key in stage]
        if not stage_cards:
            continue
        unlocked_keys.update(card.card_key for card in stage_cards)
        if len({base_word, *(card.form for card in cards if card.card_key in unlocked_keys)}) < 2:
            continue
        if sum(progress.get(card.card_key, (0, None))[0] == 3 for card in stage_cards) < 1:
            break
    return [card for card in cards if card.card_key in unlocked_keys]


def _single_token(value: str) -> str | None:
    value_tokens = tokens(value)
    if len(value_tokens) != 1:
        return None
    token = next(iter(value_tokens))
    return token if token == value.casefold() else None


def _context_support(connection: sqlite3.Connection, token_families: dict[str, set[str]], mastered_families: set[str]) -> dict[str, tuple[int, int, frozenset[str], int]]:
    """Return contextual support and mastery-aware reinforcement quality for each word family."""
    sentence_families: dict[int, set[str]] = {}
    sentence_token_families: dict[int, list[set[str]]] = {}
    token_list = list(token_families)
    for start in range(0, len(token_list), 900):
        token_chunk = token_list[start:start + 900]
        placeholders = ", ".join("?" for _ in token_chunk)
        for sentence_id, token in connection.execute(
            f"SELECT sentence_id, token_casefold FROM sentence_tokens WHERE token_casefold IN ({placeholders})",
            token_chunk,
        ):
            sentence_families.setdefault(sentence_id, set()).update(token_families[token])
            sentence_token_families.setdefault(sentence_id, []).append(token_families[token])

    sentence_counts: dict[str, set[int]] = {}
    related_families: dict[str, set[str]] = {}
    reinforcement_quality: dict[str, int] = {}
    for sentence_id, families in sentence_families.items():
        for family in families:
            sentence_counts.setdefault(family, set()).add(sentence_id)
            related_families.setdefault(family, set()).update(families - {family})
            unmastered_families: set[str] = set()
            for token_family_set in sentence_token_families[sentence_id]:
                other_families = token_family_set - {family}
                if other_families and not other_families.intersection(mastered_families):
                    unmastered_families.update(other_families)
            reinforcement_quality[family] = reinforcement_quality.get(family, 0) + _reinforcement_weight(len(unmastered_families))
    return {
        family: (
            len(related_families.get(family, set())),
            len(sentence_counts.get(family, set())),
            frozenset(related_families.get(family, set())),
            reinforcement_quality.get(family, 0),
        )
        for families in token_families.values()
        for family in families
    }


def _direct_chain_families(connection: sqlite3.Connection, token_families: dict[str, set[str]]) -> dict[str, frozenset[str]]:
    """Return vocabulary families that directly co-occur in imported sentences."""
    sentence_families: dict[int, set[str]] = defaultdict(set)
    token_list = list(token_families)
    for start in range(0, len(token_list), 900):
        token_chunk = token_list[start:start + 900]
        placeholders = ", ".join("?" for _ in token_chunk)
        for sentence_id, token in connection.execute(
            f"SELECT sentence_id, token_casefold FROM sentence_tokens WHERE token_casefold IN ({placeholders})",
            token_chunk,
        ):
            sentence_families[sentence_id].update(token_families[token])
    related: dict[str, set[str]] = defaultdict(set)
    for families in sentence_families.values():
        for family in families:
            related[family].update(families - {family})
    return {family: frozenset(other_families) for family, other_families in related.items()}


def _load_content(content_path: Path, progress_path: Path) -> tuple[dict[str, list[str]], set[str], dict[str, list[FormCard]], dict[str, list[FormCard]], dict[str, set[str]], set[str], list[Candidate]]:
    active_path_journey = get_active_path_journey(content_path, progress_path)
    with sqlite3.connect(content_path) as connection:
        connection.execute("ATTACH DATABASE ? AS progress", (str(progress_path),))
        vocabulary: dict[str, list[str]] = {}
        for word, meaning in connection.execute("SELECT vocabulary.finnish, vocabulary_meanings.meaning FROM vocabulary JOIN vocabulary_meanings ON vocabulary.id = vocabulary_meanings.vocabulary_id ORDER BY vocabulary.id, vocabulary_meanings.ordinal"):
            vocabulary.setdefault(word, []).append(meaning)
        quizzable_vocabulary = {
            word for word, in connection.execute("SELECT finnish FROM vocabulary WHERE meaning_quizzable = 1")
        }
        forms: dict[str, list[FormCard]] = {}
        for word, card_key, form, profile, prompt_label in connection.execute("SELECT vocabulary.finnish, word_forms.card_key, word_forms.form, word_forms.profile, word_forms.prompt_label FROM vocabulary JOIN word_forms ON vocabulary.id = word_forms.vocabulary_id ORDER BY vocabulary.id, word_forms.id"):
            forms.setdefault(word, []).append(FormCard(card_key, form, profile, prompt_label))
        vocabulary_scores = {
            word: score for word, score in connection.execute(
                """SELECT vocabulary.finnish, COALESCE(progress.card_progress.score, 0)
                   FROM vocabulary LEFT JOIN progress.card_progress
                   ON progress.card_progress.card_type = 'vocabulary'
                   AND progress.card_progress.base_word = vocabulary.finnish
                   AND progress.card_progress.target_form = ''"""
            )
        }
        form_progress: dict[str, dict[str, tuple[int, str | None]]] = defaultdict(dict)
        for base_word, card_key, score, practiced_at in connection.execute(
            """SELECT base_word, target_form, score, last_practiced_at
               FROM progress.card_progress WHERE card_type = 'word_form'"""
        ):
            form_progress[base_word][card_key] = (score, practiced_at)
        unlocked_forms: dict[str, list[FormCard]] = {}
        for base_word, form_cards in forms.items():
            if active_path_journey is not None:
                unlocked_forms[base_word] = [
                    card for card in form_cards
                    if base_word in active_path_journey.mastered_base_words
                    and card.card_key in active_path_journey.frontier.available_form_keys
                ]
            elif base_word not in quizzable_vocabulary or vocabulary_scores.get(base_word) == 3:
                verb_cards = [card for card in form_cards if card.profile == "verb"]
                nominal_cards = [card for card in form_cards if card.profile in {"nominal", "nominal-plural"}]
                comparison_cards = [card for card in form_cards if card.profile == "adjective-comparison"]
                unlocked_verb_cards = _unlocked_verb_cards(verb_cards, form_progress[base_word])
                unlocked_nominal_cards = _unlocked_nominal_cards(nominal_cards, form_progress[base_word])
                unlocked_comparison_cards = _unlocked_adjective_comparison_cards(comparison_cards, form_progress[base_word], base_word)
                unlocked_forms[base_word] = [
                    card for card in form_cards
                    if (card.profile == "verb" and card in unlocked_verb_cards)
                    or (card.profile in {"nominal", "nominal-plural"} and card in unlocked_nominal_cards)
                    or (card.profile == "adjective-comparison" and card in unlocked_comparison_cards)
                ]
            else:
                unlocked_forms[base_word] = []
        unlocked_form_keys = {
            base_word: {card.card_key for card in form_cards}
            for base_word, form_cards in unlocked_forms.items()
        }
        token_families: dict[str, set[str]] = {}
        contextual_token_families: dict[str, set[str]] = {}
        for base_word in quizzable_vocabulary:
            token = _single_token(base_word)
            if token is not None:
                contextual_token_families.setdefault(token, set()).add(base_word)
        for base_word, form_cards in forms.items():
            if base_word not in quizzable_vocabulary:
                continue
            for form_card in form_cards:
                token = _single_token(form_card.form)
                if token is not None:
                    token_families.setdefault(token, set()).add(base_word)
                    contextual_token_families.setdefault(token, set()).add(base_word)
        mastered_families = {
            base_word for (base_word,) in connection.execute(
                """SELECT progress.card_progress.base_word FROM progress.card_progress
                   JOIN vocabulary ON vocabulary.finnish = progress.card_progress.base_word
                   WHERE progress.card_progress.card_type = 'vocabulary'
                     AND progress.card_progress.target_form = ''
                     AND progress.card_progress.score = 3
                     AND vocabulary.meaning_quizzable = 1"""
            )
        }
        context_support = _context_support(connection, contextual_token_families, mastered_families)
        direct_chain_families = _direct_chain_families(connection, contextual_token_families)
        frequency_ranks = {token: rank for token, rank in connection.execute("SELECT token_casefold, frequency_rank FROM frequency_words")}
        focus_requests = {
            base_word: requested_at for base_word, requested_at in connection.execute(
                "SELECT base_word, requested_at FROM progress.focus_vocabulary"
            )
        }
        has_learning_sets = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'learning_sets'"
        ).fetchone() is not None
        active_learning_set_words = {
            word for (word,) in connection.execute(
                """SELECT vocabulary.finnish FROM progress.active_learning_set
                   JOIN learning_set_words ON learning_set_words.set_key = active_learning_set.set_key
                   JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id
                   WHERE active_learning_set.singleton = 1
                     AND (NOT EXISTS (SELECT 1 FROM progress.active_learning_path)
                          OR EXISTS (SELECT 1 FROM learning_paths AS active_path_content
                                     JOIN progress.active_learning_path AS active_path
                                       ON active_path.singleton = 1
                                    WHERE active_path_content.key = active_path.path_key))"""
            )
        } if has_learning_sets else set()
        if active_path_journey is not None:
            active_learning_set_words = {
                word for (word,) in connection.execute(
                    """SELECT vocabulary.finnish FROM learning_set_words
                       JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id
                       WHERE learning_set_words.set_key = ?""",
                    (active_path_journey.active_set_key,),
                )
            }
        candidates: list[Candidate] = []
        for word, score, last_practiced_at in connection.execute("SELECT vocabulary.finnish, COALESCE(progress.card_progress.score, 0), progress.card_progress.last_practiced_at FROM vocabulary LEFT JOIN progress.card_progress ON progress.card_progress.card_type = 'vocabulary' AND progress.card_progress.base_word = vocabulary.finnish AND progress.card_progress.target_form = '' WHERE vocabulary.meaning_quizzable = 1"):
            breadth, sentence_count, related_families, reinforcement_quality = context_support.get(word, (0, 0, frozenset(), 0))
            if active_path_journey is None or word in active_path_journey.released_words:
                candidates.append(Candidate("vocabulary", word, "", score, last_practiced_at, frequency_ranks.get(word.casefold()), breadth, sentence_count, related_families, reinforcement_quality, direct_chain_families.get(word, frozenset()), focus_requests.get(word), word in active_learning_set_words))
        for base_word, card_key, form, profile, score, last_practiced_at, vocabulary_score, meaning_quizzable in connection.execute("SELECT vocabulary.finnish, word_forms.card_key, word_forms.form, word_forms.profile, COALESCE(form_progress.score, 0), form_progress.last_practiced_at, COALESCE(vocabulary_progress.score, 0), vocabulary.meaning_quizzable FROM word_forms JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id LEFT JOIN progress.card_progress AS form_progress ON form_progress.card_type = 'word_form' AND form_progress.base_word = vocabulary.finnish AND form_progress.target_form = word_forms.card_key LEFT JOIN progress.card_progress AS vocabulary_progress ON vocabulary_progress.card_type = 'vocabulary' AND vocabulary_progress.base_word = vocabulary.finnish AND vocabulary_progress.target_form = ''"):
            if (active_path_journey is None or base_word in active_path_journey.released_words) and card_key in unlocked_form_keys[base_word] and len(_profile_options(unlocked_forms[base_word], profile)) >= 2:
                form_token = _single_token(form)
                candidates.append(Candidate("word_form", base_word, card_key, score, last_practiced_at, frequency_ranks.get(form_token) if form_token else None, in_active_learning_set=base_word in active_learning_set_words))
    return vocabulary, quizzable_vocabulary, forms, unlocked_forms, token_families, mastered_families, candidates


def _sentence_weight(sentence: str, token_families: dict[str, set[str]], mastered_families: set[str], excluded_family: str | None = None) -> int:
    unmastered_families: set[str] = set()
    for token in tokens(sentence):
        families = token_families.get(token, set()) - {excluded_family}
        if families and not families.intersection(mastered_families):
            unmastered_families.update(families)
    return _reinforcement_weight(len(unmastered_families))


def _reinforcement_weight(unmastered_family_count: int) -> int:
    return (16, 8, 4, 1)[min(unmastered_family_count, 3)]


def _sentence_break_weight(
    sentence_tokens: set[str],
    token_families: dict[str, set[str]],
    mastered_families: set[str],
    anchor_tokens: set[str],
    active_learning_set_tokens: set[str] | None = None,
) -> int:
    """Favor short, mastered context without rejecting less familiar sentences."""
    families = set().union(*(token_families.get(token, set()) for token in sentence_tokens))
    mastered_count = len(families.intersection(mastered_families))
    unmastered_count = len(families - mastered_families)
    anchor_count = len(sentence_tokens.intersection(anchor_tokens))
    short_sentence_bonus = 1 if len(sentence_tokens) <= 8 else 0
    familiarity_multiplier = 8 if unmastered_count <= 2 else 2 if unmastered_count == 3 else 1
    learning_set_bonus = len(sentence_tokens.intersection(active_learning_set_tokens or set())) * 2
    return max(1, 3 + mastered_count * 2 + max(0, anchor_count - 1) + learning_set_bonus + short_sentence_bonus) * familiarity_multiplier


def _weighted_sample_without_replacement(
    items: list[T], weights: list[int], limit: int, rng: random.Random
) -> list[T]:
    remaining_items = list(items)
    remaining_weights = list(weights)
    selected: list[T] = []
    while remaining_items and len(selected) < limit:
        index = rng.choices(range(len(remaining_items)), weights=remaining_weights, k=1)[0]
        selected.append(remaining_items.pop(index))
        remaining_weights.pop(index)
    return selected


def _matching_sentences(
    connection: sqlite3.Connection,
    form: str,
    token_families: dict[str, set[str]],
    mastered_families: set[str],
    target_family: str,
) -> tuple[list[tuple[str, list[str]]], list[int]]:
    form_tokens = tokens(form)
    if len(form_tokens) != 1 or next(iter(form_tokens)) != form.casefold():
        return [], []
    rows = connection.execute(
        """SELECT sentences.id, sentences.finnish FROM sentence_tokens
           JOIN sentences ON sentences.id = sentence_tokens.sentence_id
           WHERE sentence_tokens.token_casefold = ?""",
        (form.casefold(),),
    ).fetchall()
    matching: list[tuple[str, list[str]]] = []
    weights: list[int] = []
    for sentence_id, sentence in rows:
        if not matches_form(sentence, form):
            continue
        translations = [english for (english,) in connection.execute(
            "SELECT english FROM sentence_translations WHERE sentence_id = ? ORDER BY ordinal", (sentence_id,)
        )]
        matching.append((sentence, translations))
        weights.append(_sentence_weight(sentence, token_families, mastered_families, target_family))
    return matching, weights


def build_sentence_break(
    content_path: Path, progress_path: Path, limit: int = 5, rng: random.Random | None = None
) -> list[dict[str, object]]:
    """Return mastery-aware contextual sentences for recently practised mastered cards."""
    rng = rng or random.Random()
    with sqlite3.connect(content_path) as connection:
        connection.execute("ATTACH DATABASE ? AS progress", (str(progress_path),))
        mastered_rows = connection.execute(
            """SELECT CASE progress.card_progress.card_type
                       WHEN 'vocabulary' THEN vocabulary.finnish
                       ELSE word_forms.form
                     END
               FROM progress.card_progress
               LEFT JOIN vocabulary ON progress.card_progress.base_word = vocabulary.finnish
               LEFT JOIN word_forms ON progress.card_progress.card_type = 'word_form'
                  AND word_forms.vocabulary_id = vocabulary.id
                  AND progress.card_progress.target_form = word_forms.card_key
               WHERE progress.card_progress.score = 3
                 AND ((progress.card_progress.card_type = 'vocabulary'
                       AND progress.card_progress.target_form = '' AND vocabulary.id IS NOT NULL)
                      OR word_forms.id IS NOT NULL)
               ORDER BY progress.card_progress.last_practiced_at DESC
               LIMIT 30"""
        ).fetchall()
        recent_surfaces = [
            token for (surface,) in mastered_rows if surface and (token := _single_token(surface)) is not None
        ]
        has_learning_sets = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'learning_sets'"
        ).fetchone() is not None
        active_rows = connection.execute(
            """SELECT vocabulary.finnish FROM progress.active_learning_set
               JOIN learning_set_words ON learning_set_words.set_key = active_learning_set.set_key
               JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id
               WHERE active_learning_set.singleton = 1
                 AND (NOT EXISTS (SELECT 1 FROM progress.active_learning_path)
                      OR EXISTS (SELECT 1 FROM learning_paths AS active_path_content
                                 JOIN progress.active_learning_path AS active_path
                                   ON active_path.singleton = 1
                                WHERE active_path_content.key = active_path.path_key))
               UNION
               SELECT word_forms.form FROM progress.active_learning_set
               JOIN learning_set_words ON learning_set_words.set_key = active_learning_set.set_key
               JOIN word_forms ON word_forms.vocabulary_id = learning_set_words.vocabulary_id
               WHERE active_learning_set.singleton = 1
                 AND (NOT EXISTS (SELECT 1 FROM progress.active_learning_path)
                      OR EXISTS (SELECT 1 FROM learning_paths AS active_path_content
                                 JOIN progress.active_learning_path AS active_path
                                   ON active_path.singleton = 1
                                WHERE active_path_content.key = active_path.path_key))"""
        ).fetchall() if has_learning_sets else []
        active_learning_set_tokens = {
            token for (surface,) in active_rows if surface and (token := _single_token(surface)) is not None
        }
        surfaces = list(dict.fromkeys([*recent_surfaces, *active_learning_set_tokens]))
        if not surfaces:
            return []
        placeholders = ", ".join("?" for _ in surfaces)
        sentence_rows = connection.execute(
            f"""SELECT sentences.id, sentences.finnish FROM sentence_tokens
                JOIN sentences ON sentences.id = sentence_tokens.sentence_id
                WHERE sentence_tokens.token_casefold IN ({placeholders})
                GROUP BY sentences.id""",
            surfaces,
        ).fetchall()
        if not sentence_rows:
            return []
        sentence_ids = [sentence_id for sentence_id, _ in sentence_rows]
        sentence_token_sets: dict[int, set[str]] = defaultdict(set)
        for start in range(0, len(sentence_ids), 900):
            sentence_chunk = sentence_ids[start:start + 900]
            token_placeholders = ", ".join("?" for _ in sentence_chunk)
            for sentence_id, token in connection.execute(
                f"SELECT sentence_id, token_casefold FROM sentence_tokens WHERE sentence_id IN ({token_placeholders})",
                sentence_chunk,
            ):
                sentence_token_sets[sentence_id].add(token)
        token_families: dict[str, set[str]] = defaultdict(set)
        for base_word, in connection.execute("SELECT finnish FROM vocabulary WHERE meaning_quizzable = 1"):
            token = _single_token(base_word)
            if token is not None:
                token_families[token].add(base_word)
        for base_word, form in connection.execute(
            """SELECT vocabulary.finnish, word_forms.form FROM word_forms
               JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id
               WHERE vocabulary.meaning_quizzable = 1"""
        ):
            token = _single_token(form)
            if token is not None:
                token_families[token].add(base_word)
        mastered_families = {
            base_word for (base_word,) in connection.execute(
                """SELECT progress.card_progress.base_word FROM progress.card_progress
                   JOIN vocabulary ON vocabulary.finnish = progress.card_progress.base_word
                   WHERE progress.card_progress.card_type = 'vocabulary'
                     AND progress.card_progress.target_form = ''
                     AND progress.card_progress.score = 3
                     AND vocabulary.meaning_quizzable = 1"""
            )
        }
        weights = [
            _sentence_break_weight(sentence_token_sets[sentence_id], token_families, mastered_families, set(surfaces), active_learning_set_tokens)
            for sentence_id, _ in sentence_rows
        ]
        sentence_rows = _weighted_sample_without_replacement(sentence_rows, weights, limit, rng)
        result: list[dict[str, object]] = []
        for sentence_id, finnish in sentence_rows:
            translations = [english for (english,) in connection.execute(
                "SELECT english FROM sentence_translations WHERE sentence_id = ? ORDER BY ordinal", (sentence_id,)
            )]
            result.append({"finnish": finnish, "english_translations": translations})
        return result


def _options(texts: list[str], correct_text: str, rng: random.Random) -> tuple[list[dict[str, str]], str]:
    options = [{"id": str(uuid.uuid4()), "text": text} for text in texts]
    correct_id = next(option["id"] for option in options if option["text"] == correct_text)
    rng.shuffle(options)
    return options, correct_id


def _government_guide_keys(sentence: str, surfaces: dict[str, set[str]]) -> set[str]:
    """Match only a selected sentence, accepting a terminal -ko/-kö question particle."""
    sentence_tokens = tokens(sentence)
    variants = sentence_tokens | {token[:-2] for token in sentence_tokens if token.endswith(("ko", "kö")) and len(token) > 2}
    return {guide_key for guide_key, guide_surfaces in surfaces.items() if variants.intersection(guide_surfaces)}


def build_batch(content_path: Path, progress_path: Path, batch_size: int, rng: random.Random | None = None) -> list[dict[str, object]]:
    rng = rng or random.Random()
    vocabulary, quizzable_vocabulary, forms, unlocked_forms, token_families, mastered_families, candidates = _load_content(content_path, progress_path)
    questions: list[dict[str, object]] = []
    selected_cards = select_candidates(candidates, batch_size, rng)
    with sqlite3.connect(content_path) as connection:
        grammar_guides: dict[str, list[dict[str, object]]] = {}
        government_surfaces: dict[str, set[str]] = {}
        imperative_surfaces: dict[str, set[str]] = {}
        imperative_guides: dict[str, dict[str, object]] = {}
        possessive_surfaces: dict[str, set[str]] = {}
        possessive_guides: dict[str, dict[str, object]] = {}
        learning_landmarks: list[dict[str, object]] = []
        try:
            connection.execute("ATTACH DATABASE ? AS progress", (str(progress_path),))
            guide_rows = connection.execute(
                """SELECT grammar_guides.key, grammar_guides.kind, grammar_guide_triggers.target_form, grammar_guides.title,
                          grammar_guides.summary, grammar_guides.examples_json,
                          grammar_guide_progress.guide_key IS NOT NULL
                   FROM grammar_guides
                   JOIN grammar_guide_triggers ON grammar_guide_triggers.guide_key = grammar_guides.key
                   LEFT JOIN progress.grammar_guide_progress
                     ON grammar_guide_progress.guide_key = grammar_guides.key
                   ORDER BY grammar_guide_triggers.target_form,
                            CASE grammar_guides.kind WHEN 'form' THEN 0 ELSE 1 END,
                            grammar_guides.key"""
            ).fetchall()
            for key, kind, target_form, title, summary, examples_json, seen in guide_rows:
                grammar_guides.setdefault(target_form, []).append({
                    "key": key, "kind": kind, "title": title, "summary": summary,
                    "examples": [{"finnish": finnish, "english": english} for finnish, english in json.loads(examples_json)],
                    "seen": bool(seen),
                })
            for key, surface in connection.execute("SELECT guide_key, surface FROM grammar_guide_government_surfaces"):
                government_surfaces.setdefault(key, set()).add(surface)
            for key, title, summary, examples_json, seen, surface in connection.execute(
                """SELECT grammar_guides.key, grammar_guides.title, grammar_guides.summary, grammar_guides.examples_json,
                          grammar_guide_progress.guide_key IS NOT NULL, grammar_guide_imperative_surfaces.surface
                   FROM grammar_guides JOIN grammar_guide_imperative_surfaces ON grammar_guide_imperative_surfaces.guide_key = grammar_guides.key
                   LEFT JOIN progress.grammar_guide_progress ON grammar_guide_progress.guide_key = grammar_guides.key"""
            ):
                imperative_surfaces.setdefault(key, set()).add(surface)
                imperative_guides[key] = {"key": key, "kind": "awareness", "title": title, "summary": summary, "examples": [{"finnish": a, "english": b} for a,b in json.loads(examples_json)], "seen": bool(seen), "sentence_specific": True}
            for key, title, summary, examples_json, seen, surface in connection.execute(
                """SELECT grammar_guides.key, grammar_guides.title, grammar_guides.summary, grammar_guides.examples_json,
                          grammar_guide_progress.guide_key IS NOT NULL, grammar_guide_possessive_surfaces.surface
                   FROM grammar_guides JOIN grammar_guide_possessive_surfaces ON grammar_guide_possessive_surfaces.guide_key = grammar_guides.key
                   LEFT JOIN progress.grammar_guide_progress ON grammar_guide_progress.guide_key = grammar_guides.key"""
            ):
                possessive_surfaces.setdefault(key, set()).add(surface)
                possessive_guides[key] = {"key": key, "kind": "awareness", "title": title, "summary": summary, "examples": [{"finnish": a, "english": b} for a,b in json.loads(examples_json)], "seen": bool(seen), "sentence_specific": True}
            landmark_rows = connection.execute(
                """SELECT learning_landmarks.key, learning_landmarks.target_type, learning_landmarks.target_key,
                          learning_landmarks.title, learning_landmarks.summary, learning_landmarks.examples_json,
                          learning_landmark_progress.landmark_key IS NOT NULL
                   FROM learning_landmarks
                   LEFT JOIN progress.learning_landmark_progress ON learning_landmark_progress.landmark_key = learning_landmarks.key
                   WHERE (learning_landmarks.target_type = 'path' AND learning_landmarks.target_key = (SELECT path_key FROM progress.active_learning_path WHERE singleton = 1))
                      OR (learning_landmarks.target_type = 'set' AND learning_landmarks.target_key = (SELECT set_key FROM progress.active_learning_set WHERE singleton = 1))
                   ORDER BY CASE learning_landmarks.target_type WHEN 'path' THEN 0 ELSE 1 END"""
            ).fetchall()
            learning_landmarks = [{"key": key, "target_type": target_type, "target_key": target_key, "title": title, "summary": summary, "examples": [{"finnish": a, "english": b} for a,b in json.loads(examples)], "seen": bool(seen)} for key, target_type, target_key, title, summary, examples, seen in landmark_rows]
        except sqlite3.OperationalError:
            # Content imported before grammar guides remains usable.
            grammar_guides = {}
            government_surfaces = {}
            imperative_surfaces = {}
            imperative_guides = {}
            possessive_surfaces = {}
            possessive_guides = {}
            learning_landmarks = []
        for card in selected_cards:
            if card.card_type == "vocabulary":
                correct_text = " / ".join(vocabulary[card.base_word])
                distractors = list({
                    " / ".join(meanings)
                    for word, meanings in vocabulary.items()
                    if word != card.base_word and word in quizzable_vocabulary and " / ".join(meanings) != correct_text
                })
                rng.shuffle(distractors)
                options, correct_id = _options([correct_text, *distractors[:3]], correct_text, rng)
                prompt, hint, english_translations = card.base_word, None, []
            else:
                form_card = next(form for form in forms[card.base_word] if form.card_key == card.target_form)
                branch_forms = _profile_options(unlocked_forms[card.base_word], form_card.profile)
                if form_card.profile == "adjective-comparison":
                    branch_forms = list(dict.fromkeys([card.base_word, *branch_forms]))
                distractors = [form for form in branch_forms if form != form_card.form]
                rng.shuffle(distractors)
                options, correct_id = _options([form_card.form, *distractors[:3]], form_card.form, rng)
                prompt, hint, english_translations = form_card.prompt_label, card.base_word, []
                if card.score == 3:
                    matching, weights = _matching_sentences(connection, form_card.form, token_families, mastered_families, card.base_word)
                    if matching:
                        sentence, english_translations = rng.choices(matching, weights=weights, k=1)[0]
                        prompt = blank_form(sentence, form_card.form)
                        hint = None
            guides = [guide for guide in grammar_guides.get(card.target_form, []) if guide["key"] not in government_surfaces]
            if card.score == 3 and hint is None:
                matching_government_guides = _government_guide_keys(prompt, government_surfaces)
                guides.extend({**guide, "sentence_specific": True} for guide in grammar_guides.get(card.target_form, []) if guide["key"] in matching_government_guides)
                guides.extend(imperative_guides[key] for key in _government_guide_keys(prompt, imperative_surfaces))
                guides.extend(possessive_guides[key] for key in _government_guide_keys(prompt, possessive_surfaces))
            questions.append({"question_id": str(uuid.uuid4()), "card": {"type": card.card_type, "base_word": card.base_word, "target_form": card.target_form}, "score": card.score, "prompt": prompt, "hint": hint, "english_translations": english_translations, "options": options, "correct_option_id": correct_id, "grammar_guides": guides, "learning_landmarks": learning_landmarks})
    consume_focus_words(progress_path, [
        card.base_word for card in selected_cards
        if card.card_type == "vocabulary" and card.focus_requested_at is not None
    ])
    return questions
