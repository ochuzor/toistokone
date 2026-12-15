from __future__ import annotations

import json
import math
import random
import re
import sqlite3
import uuid
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import TypeVar

from .db import attach_user_progress, consume_focus_words, get_active_path_journey, get_active_set_journey, get_free_practice_journey, get_learning_journey_summary, get_path_base_introduction_batch_count, get_path_grammar_focus
from .guidance import card_guidance, sentence_guidance
from .journey import grammar_family_label, grammar_waves
from .sentences import blank_form, matches_form, tokens
from ..sqlite import open_connection


T = TypeVar("T")
ACCELERATED_FORM_INTRODUCTION_BASE_PERCENT = 0.6


def _sentence_graph_segments(sentence: str, sources: list[str]) -> list[dict[str, str | None]]:
    """Split a sentence into plain and authored word-graph source segments."""
    matches: list[tuple[int, int, str]] = []
    for source in sorted(set(sources), key=lambda value: (-len(value), value.casefold())):
        pattern = re.compile(rf"(?<!\w){re.escape(source)}(?!\w)", re.IGNORECASE)
        matches.extend((match.start(), match.end(), source) for match in pattern.finditer(sentence))
    matches.sort(key=lambda match: (match[0], -(match[1] - match[0]), match[2].casefold()))

    segments: list[dict[str, str | None]] = []
    position = 0
    for start, end, source in matches:
        if start < position:
            continue
        if start > position:
            segments.append({"text": sentence[position:start], "word_graph_source": None})
        segments.append({"text": sentence[start:end], "word_graph_source": source})
        position = end
    if position < len(sentence):
        segments.append({"text": sentence[position:], "word_graph_source": None})
    return segments or [{"text": sentence, "word_graph_source": None}]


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
    form_available_batch_count: int = 0
    form_available_since: str | None = None
    form_introduced_at: str | None = None
    current_set_base: bool = False
    prior_set_base_priority: tuple[Fraction, int] | None = None


@dataclass(frozen=True)
class BatchBuild:
    questions: list[dict[str, object]]
    eligible_new_form_keys: frozenset[tuple[str, str]]
    introduced_new_form_keys: frozenset[tuple[str, str]]
    active_path_base_cadence: tuple[str, str] | None = None
    active_path_grammar_focus: tuple[str, str, int, tuple[str, ...]] | None = None


@dataclass(frozen=True)
class FormCard:
    card_key: str
    form: str
    profile: str
    prompt_label: str


def select_candidates(
    candidates: list[Candidate], batch_size: int, rng: random.Random, *, prior_base_due: bool = False,
    path_wide_form_admission: bool = False, grammar_focus_family: str | None = None,
) -> list[Candidate]:
    """Apply review quotas with reserved new-form and active-path base-word slots."""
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
    current_set_base_cards = [card for card in candidates if card.card_type == "vocabulary" and card.current_set_base]
    released_path_base_cards = [card for card in candidates if card.card_type == "vocabulary"]
    accelerated_form_introduction = (
        path_wide_form_admission
        and bool(released_path_base_cards)
        and sum(card.score >= 2 for card in released_path_base_cards) / len(released_path_base_cards)
        >= ACCELERATED_FORM_INTRODUCTION_BASE_PERCENT
    )
    eligible_form_cards = [card for card in candidates if card.card_type == "word_form"]
    new_form_candidates = [
        card for card in candidates
        if card.card_type == "word_form"
        and card.score == 0
        and card.last_practiced_at is None
        and card.form_introduced_at is None
    ]
    if path_wide_form_admission:
        reserved_new_form = _select_path_wide_new_forms(
            eligible_form_cards, new_form_candidates, 2 if accelerated_form_introduction else 1, rng, grammar_focus_family,
        )
    else:
        reserved_new_form = _select_new_forms(new_form_candidates, 1, rng)
    base_slot_available = batch_size - quota_12 - len(reserved_new_form)
    reserved_current_base = _select_current_set_base_vocabulary(candidates, 1) if base_slot_available > 0 else []
    selected_base_keys = {(card.card_type, card.base_word, card.target_form) for card in reserved_current_base}
    reserve_prior_base = base_slot_available > len(reserved_current_base) or (prior_base_due and bool(reserved_current_base))
    reserved_prior_base = _select_prior_set_base_vocabulary(candidates, 1, selected_base_keys) if reserve_prior_base else []
    reserved_new_base = [*reserved_current_base, *reserved_prior_base]
    quota_3 = batch_size - quota_12 - len(reserved_new_form) - len(reserved_new_base)
    selected = take([card for card in candidates if card.score in (1, 2)], quota_12)
    selected.extend(take([card for card in candidates if card.score == 3], quota_3))
    selected.extend(reserved_new_form)
    selected.extend(reserved_new_base)
    if len(selected) < batch_size:
        selected_keys = {(card.card_type, card.base_word, card.target_form) for card in selected}
        fallback_cards = [
            card for card in candidates
            if card.score == 0 and (card.card_type, card.base_word, card.target_form) not in selected_keys
            and (
                grammar_focus_family is None
                or card.card_type != "word_form"
                or card.form_introduced_at is not None
                or _form_family_key(card) == grammar_focus_family
            )
        ]
        selected.extend(take(
            [*fallback_cards],
            min(5 - len(reserved_new_form) - len(reserved_new_base), batch_size - len(selected)),
            prioritize_new_cards=True,
        ))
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
    """Select overdue forms first, then common unpractised forms with randomized ties."""
    shuffled = list(candidates)
    rng.shuffle(shuffled)
    shuffled.sort(key=lambda candidate: (
        candidate.form_available_batch_count < 3,
        candidate.form_available_since or "",
        not candidate.in_active_learning_set,
        candidate.frequency_rank is None,
        candidate.frequency_rank or 0,
    ))
    return shuffled[:limit]


def _form_family_key(card: Candidate) -> str | None:
    for wave in grammar_waves():
        for family in wave.families:
            if card.target_form in family.form_keys:
                return family.key
    return None


def _select_path_wide_new_forms(
    eligible_forms: list[Candidate], new_forms: list[Candidate], limit: int, rng: random.Random, focus_family_key: str | None = None,
) -> list[Candidate]:
    """Spread path form admissions across grammar, form type, and base words."""
    eligible = [card for card in eligible_forms if _form_family_key(card) is not None and (focus_family_key is None or _form_family_key(card) == focus_family_key)]
    selected: list[Candidate] = []
    selected_keys: set[tuple[str, str]] = set()

    def coverage(cards: list[Candidate]) -> Fraction:
        admitted = sum(
            card.form_introduced_at is not None or (card.base_word, card.target_form) in selected_keys
            for card in cards
        )
        return Fraction(admitted, len(cards))

    while len(selected) < limit:
        remaining = [
            card for card in new_forms
            if (card.base_word, card.target_form) not in selected_keys and _form_family_key(card) is not None and (focus_family_key is None or _form_family_key(card) == focus_family_key)
        ]
        if not remaining:
            break
        family_candidates: dict[str, list[Candidate]] = defaultdict(list)
        for card in remaining:
            family_key = _form_family_key(card)
            if family_key is not None:
                family_candidates[family_key].append(card)
        family_key = min(
            family_candidates,
            key=lambda key: (coverage([card for card in eligible if _form_family_key(card) == key]), key),
        )
        family_forms = family_candidates[family_key]
        form_keys = {card.target_form for card in family_forms}
        target_form = min(
            form_keys,
            key=lambda key: (coverage([card for card in eligible if card.target_form == key]), key),
        )
        form_candidates = [card for card in family_forms if card.target_form == target_form]
        shuffled = list(form_candidates)
        rng.shuffle(shuffled)
        shuffled.sort(key=lambda card: (
            coverage([candidate for candidate in eligible if candidate.base_word == card.base_word]),
            card.frequency_rank is None,
            card.frequency_rank or 0,
        ))
        chosen = shuffled[0]
        selected.append(chosen)
        selected_keys.add((chosen.base_word, chosen.target_form))
    return selected


def _grammar_family_order() -> tuple[str, ...]:
    return tuple(family.key for wave in grammar_waves() for family in wave.families)


def _resolve_path_grammar_focus(
    progress_path: Path, path_key: str, candidates: list[Candidate],
) -> tuple[str | None, tuple[str, str, int, tuple[str, ...]] | None]:
    """Keep a learning path on one new-form family until its short exposure pass is done."""
    fresh = [card for card in candidates if card.card_type == "word_form" and card.score == 0 and card.last_practiced_at is None and card.form_introduced_at is None]
    by_family: dict[str, list[Candidate]] = defaultdict(list)
    for card in fresh:
        if (family := _form_family_key(card)) is not None:
            by_family[family].append(card)
    previous = get_path_grammar_focus(progress_path, path_key)
    if previous is not None and not previous["complete"] and any(
        _form_family_key(card) == previous["family_key"] for card in candidates if card.card_type == "word_form"
    ):
        return str(previous["family_key"]), None
    if not by_family:
        return None, None
    order = _grammar_family_order()
    if previous is None or previous["family_key"] not in order:
        family_key = next(key for key in order if key in by_family)
    else:
        current_index = order.index(str(previous["family_key"]))
        later = [key for key in order[current_index + 1:] if key in by_family]
        if later:
            family_key = later[0]
        else:
            # A complete pass through the open families starts again at the least admitted one.
            family_key = min(by_family, key=lambda key: (
                sum(card.form_introduced_at is not None for card in candidates if _form_family_key(card) == key), key,
            ))
    family_cards = by_family[family_key]
    required = tuple(sorted({card.target_form for card in family_cards}))
    target = min(12, len({(card.base_word, card.target_form) for card in family_cards}))
    return family_key, (path_key, family_key, target, required)


def _select_current_set_base_vocabulary(candidates: list[Candidate], limit: int) -> list[Candidate]:
    """Reserve the regular new-base slot for the active path's current set."""
    eligible = [
        card for card in candidates
        if card.card_type == "vocabulary"
        and card.score == 0
        and card.current_set_base
    ]
    selected: list[Candidate] = []
    while eligible and len(selected) < limit:
        card = min(
            eligible,
            key=lambda candidate: (
                candidate.last_practiced_at is not None,
                candidate.last_practiced_at or "",
                _new_vocabulary_key(candidate, frozenset()),
            ),
        )
        selected.append(card)
        eligible.remove(card)
    return selected


def _select_prior_set_base_vocabulary(
    candidates: list[Candidate], limit: int, excluded_keys: set[tuple[str, str, str]] | None = None
) -> list[Candidate]:
    """Reserve an occasional base card from the least-covered earlier released set."""
    excluded_keys = excluded_keys or set()
    eligible = [
        card for card in candidates
        if card.card_type == "vocabulary"
        and card.score == 0
        and card.prior_set_base_priority is not None
        and (card.card_type, card.base_word, card.target_form) not in excluded_keys
    ]
    selected: list[Candidate] = []
    while eligible and len(selected) < limit:
        card = min(
            eligible,
            key=lambda candidate: (
                candidate.prior_set_base_priority,
                candidate.last_practiced_at is not None,
                candidate.last_practiced_at or "",
                _new_vocabulary_key(candidate, frozenset()),
            ),
        )
        selected.append(card)
        eligible.remove(card)
    return selected


def _profile_options(cards: list[FormCard], profile: str) -> list[str]:
    return list(dict.fromkeys(card.form for card in cards if card.profile == profile))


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


def _load_content(content_path: Path, progress_path: Path) -> tuple[dict[str, list[str]], set[str], dict[str, list[FormCard]], dict[str, list[FormCard]], dict[str, set[str]], set[str], list[Candidate], bool, tuple[str, str] | None]:
    active_path_journey = get_active_path_journey(content_path, progress_path)
    active_set_journey = get_active_set_journey(content_path, progress_path) if active_path_journey is None else None
    free_practice_journey = get_free_practice_journey(content_path, progress_path) if active_path_journey is None else None
    with open_connection(content_path) as connection:
        attach_user_progress(connection, progress_path)
        vocabulary: dict[str, list[str]] = {}
        for word, meaning in connection.execute("SELECT vocabulary.finnish, vocabulary_meanings.meaning FROM vocabulary JOIN vocabulary_meanings ON vocabulary.id = vocabulary_meanings.vocabulary_id ORDER BY vocabulary.id, vocabulary_meanings.ordinal"):
            vocabulary.setdefault(word, []).append(meaning)
        quizzable_vocabulary = {
            word for word, in connection.execute("SELECT finnish FROM vocabulary WHERE meaning_quizzable = 1")
        }
        forms: dict[str, list[FormCard]] = {}
        for word, card_key, form, profile, prompt_label in connection.execute("SELECT vocabulary.finnish, word_forms.card_key, word_forms.form, word_forms.profile, word_forms.prompt_label FROM vocabulary JOIN word_forms ON vocabulary.id = word_forms.vocabulary_id ORDER BY vocabulary.id, word_forms.id"):
            forms.setdefault(word, []).append(FormCard(card_key, form, profile, prompt_label))
        unlocked_forms: dict[str, list[FormCard]] = {}
        for base_word, form_cards in forms.items():
            journey = active_path_journey
            if journey is None and active_set_journey is not None and base_word in active_set_journey.released_words:
                journey = active_set_journey
            if journey is None:
                journey = free_practice_journey
            unlocked_forms[base_word] = [
                card for card in form_cards
                if journey is not None
                and base_word in journey.mastered_base_words
                and card.card_key in journey.frontier.available_form_keys
            ]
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
                """SELECT user_card_progress.base_word FROM user_card_progress
                   JOIN vocabulary ON vocabulary.finnish = user_card_progress.base_word
                   WHERE user_card_progress.card_type = 'vocabulary'
                     AND user_card_progress.target_form = ''
                     AND user_card_progress.score = 3
                     AND vocabulary.meaning_quizzable = 1"""
            )
        }
        context_support = _context_support(connection, contextual_token_families, mastered_families)
        direct_chain_families = _direct_chain_families(connection, contextual_token_families)
        frequency_ranks = {token: rank for token, rank in connection.execute("SELECT token_casefold, frequency_rank FROM frequency_words")}
        focus_requests = {
            base_word: requested_at for base_word, requested_at in connection.execute(
                "SELECT base_word, requested_at FROM user_focus_vocabulary"
            )
        }
        has_learning_sets = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'learning_sets'"
        ).fetchone() is not None
        active_learning_set_words = {
            word for (word,) in connection.execute(
                """SELECT vocabulary.finnish FROM user_active_learning_set AS active_learning_set
                   JOIN learning_set_words ON learning_set_words.set_key = active_learning_set.set_key
                   JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id
                   WHERE active_learning_set.singleton = 1
                     AND (NOT EXISTS (SELECT 1 FROM user_active_learning_path)
                          OR EXISTS (SELECT 1 FROM learning_paths AS active_path_content
                                     JOIN user_active_learning_path AS active_path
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
        current_set_base_words: set[str] = set()
        prior_set_base_priorities: dict[str, tuple[Fraction, int]] = {}
        prior_base_due = False
        if active_path_journey is not None:
            issued_batch_count = get_path_base_introduction_batch_count(
                progress_path, active_path_journey.path_key, active_path_journey.active_set_key
            )
            prior_base_due = (issued_batch_count + 1) % 3 == 0
            coverage_rows = connection.execute(
                """SELECT learning_path_sets.set_key, learning_path_sets.ordinal,
                          COUNT(CASE WHEN vocabulary.meaning_quizzable = 1 THEN 1 END),
                          COUNT(CASE WHEN vocabulary.meaning_quizzable = 1
                                       AND COALESCE(vocabulary_progress.score, 0) >= 1 THEN 1 END)
                   FROM learning_path_sets
                   JOIN learning_set_words ON learning_set_words.set_key = learning_path_sets.set_key
                   JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id
                   LEFT JOIN user_card_progress AS vocabulary_progress
                     ON vocabulary_progress.card_type = 'vocabulary'
                    AND vocabulary_progress.base_word = vocabulary.finnish
                    AND vocabulary_progress.target_form = ''
                   WHERE learning_path_sets.path_key = ?
                     AND learning_path_sets.ordinal <= (
                         SELECT ordinal FROM learning_path_sets
                         WHERE path_key = ? AND set_key = ?
                     )
                   GROUP BY learning_path_sets.set_key, learning_path_sets.ordinal""",
                (active_path_journey.path_key, active_path_journey.path_key, active_path_journey.active_set_key),
            ).fetchall()
            set_priorities = {
                set_key: (Fraction(qualified, total), ordinal)
                for set_key, ordinal, total, qualified in coverage_rows
                if total
            }
            for set_key, word in connection.execute(
                """SELECT learning_set_words.set_key, vocabulary.finnish
                   FROM learning_path_sets
                   JOIN learning_set_words ON learning_set_words.set_key = learning_path_sets.set_key
                   JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id
                   WHERE learning_path_sets.path_key = ?
                     AND learning_path_sets.ordinal <= (
                         SELECT ordinal FROM learning_path_sets
                         WHERE path_key = ? AND set_key = ?
                     )
                     AND vocabulary.meaning_quizzable = 1""",
                (active_path_journey.path_key, active_path_journey.path_key, active_path_journey.active_set_key),
            ):
                if set_key == active_path_journey.active_set_key:
                    current_set_base_words.add(word)
                else:
                    priority = set_priorities.get(set_key)
                    if priority is not None:
                        existing = prior_set_base_priorities.get(word)
                        prior_set_base_priorities[word] = priority if existing is None else min(existing, priority)
        candidates: list[Candidate] = []
        for word, score, last_practiced_at in connection.execute("SELECT vocabulary.finnish, COALESCE(user_card_progress.score, 0), user_card_progress.last_practiced_at FROM vocabulary LEFT JOIN user_card_progress ON user_card_progress.card_type = 'vocabulary' AND user_card_progress.base_word = vocabulary.finnish AND user_card_progress.target_form = '' WHERE vocabulary.meaning_quizzable = 1"):
            breadth, sentence_count, related_families, reinforcement_quality = context_support.get(word, (0, 0, frozenset(), 0))
            if active_path_journey is None or word in active_path_journey.released_words:
                candidates.append(Candidate("vocabulary", word, "", score, last_practiced_at, frequency_ranks.get(word.casefold()), breadth, sentence_count, related_families, reinforcement_quality, direct_chain_families.get(word, frozenset()), focus_requests.get(word), word in active_learning_set_words, current_set_base=word in current_set_base_words, prior_set_base_priority=prior_set_base_priorities.get(word)))
        for base_word, card_key, form, profile, score, last_practiced_at, vocabulary_score, meaning_quizzable, available_batch_count, available_since, introduced_at in connection.execute("SELECT vocabulary.finnish, word_forms.card_key, word_forms.form, word_forms.profile, COALESCE(form_progress.score, 0), form_progress.last_practiced_at, COALESCE(vocabulary_progress.score, 0), vocabulary.meaning_quizzable, COALESCE(form_introduction_progress.available_batch_count, 0), form_introduction_progress.available_since, form_introduction_progress.introduced_at FROM word_forms JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id LEFT JOIN user_card_progress AS form_progress ON form_progress.card_type = 'word_form' AND form_progress.base_word = vocabulary.finnish AND form_progress.target_form = word_forms.card_key LEFT JOIN user_card_progress AS vocabulary_progress ON vocabulary_progress.card_type = 'vocabulary' AND vocabulary_progress.base_word = vocabulary.finnish AND vocabulary_progress.target_form = '' LEFT JOIN user_form_introduction_progress AS form_introduction_progress ON form_introduction_progress.base_word = vocabulary.finnish AND form_introduction_progress.target_form = word_forms.card_key"):
            if (active_path_journey is None or base_word in active_path_journey.released_words) and card_key in unlocked_form_keys[base_word] and len(_profile_options(unlocked_forms[base_word], profile)) >= 2:
                form_token = _single_token(form)
                candidates.append(Candidate("word_form", base_word, card_key, score, last_practiced_at, frequency_ranks.get(form_token) if form_token else None, in_active_learning_set=base_word in active_learning_set_words, form_available_batch_count=available_batch_count, form_available_since=available_since, form_introduced_at=introduced_at))
    return vocabulary, quizzable_vocabulary, forms, unlocked_forms, token_families, mastered_families, candidates, prior_base_due, (active_path_journey.path_key, active_path_journey.active_set_key) if active_path_journey is not None else None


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
    with open_connection(content_path) as connection:
        attach_user_progress(connection, progress_path)
        mastered_rows = connection.execute(
            """SELECT CASE user_card_progress.card_type
                       WHEN 'vocabulary' THEN vocabulary.finnish
                       ELSE word_forms.form
                     END
               FROM user_card_progress
               LEFT JOIN vocabulary ON user_card_progress.base_word = vocabulary.finnish
               LEFT JOIN word_forms ON user_card_progress.card_type = 'word_form'
                  AND word_forms.vocabulary_id = vocabulary.id
                  AND user_card_progress.target_form = word_forms.card_key
               WHERE user_card_progress.score = 3
                 AND ((user_card_progress.card_type = 'vocabulary'
                       AND user_card_progress.target_form = '' AND vocabulary.id IS NOT NULL)
                      OR word_forms.id IS NOT NULL)
               ORDER BY user_card_progress.last_practiced_at DESC
               LIMIT 30"""
        ).fetchall()
        recent_surfaces = [
            token for (surface,) in mastered_rows if surface and (token := _single_token(surface)) is not None
        ]
        spoken_guides_by_surface: dict[str, list[dict[str, object]]] = defaultdict(list)
        sentence_guides_by_surface: dict[str, list[dict[str, object]]] = defaultdict(list)
        sentence_notes_by_finnish: dict[str, list[dict[str, object]]] = defaultdict(list)
        try:
            word_graph_sources = [
                source for (source,) in connection.execute(
                    "SELECT source FROM word_graph_edges GROUP BY source_casefold ORDER BY LENGTH(source) DESC, source"
                )
            ]
        except sqlite3.OperationalError:
            word_graph_sources = []
        try:
            spoken_rows = connection.execute(
                """SELECT grammar_guide_spoken_surfaces.surface,
                          grammar_guide_spoken_surfaces.standard_surface,
                          grammar_guides.key, grammar_guides.kind, grammar_guides.title,
                          grammar_guides.summary, grammar_guides.examples_json,
                          grammar_guide_progress.guide_key IS NOT NULL
                   FROM grammar_guide_spoken_surfaces
                   JOIN grammar_guides ON grammar_guides.key = grammar_guide_spoken_surfaces.guide_key
                   LEFT JOIN user_grammar_guide_progress AS grammar_guide_progress
                     ON grammar_guide_progress.guide_key = grammar_guides.key"""
            ).fetchall()
        except sqlite3.OperationalError:
            spoken_rows = []
        mastered_surface_set = set(recent_surfaces)
        eligible_spoken_surfaces = {
            surface
            for surface, standard, key, kind, title, summary, examples_json, seen in spoken_rows
            if standard in mastered_surface_set
        }
        for surface, standard, key, kind, title, summary, examples_json, seen in spoken_rows:
            if surface in eligible_spoken_surfaces:
                spoken_guides_by_surface[surface].append({
                    "key": key, "kind": kind, "title": title, "summary": summary,
                    "examples": [{"finnish": finnish, "english": english} for finnish, english in json.loads(examples_json)],
                    "seen": bool(seen), "sentence_specific": True,
                })
        try:
            sentence_guide_rows = connection.execute(
                """SELECT grammar_guide_sentence_surfaces.surface,
                          grammar_guides.key, grammar_guides.kind, grammar_guides.title,
                          grammar_guides.summary, grammar_guides.examples_json,
                          grammar_guide_progress.guide_key IS NOT NULL
                   FROM grammar_guide_sentence_surfaces
                   JOIN grammar_guides ON grammar_guides.key = grammar_guide_sentence_surfaces.guide_key
                   LEFT JOIN user_grammar_guide_progress AS grammar_guide_progress
                     ON grammar_guide_progress.guide_key = grammar_guides.key
                   WHERE grammar_guides.sentence_trigger = 'surfaces'
                     AND NOT EXISTS (
                       SELECT 1
                       FROM grammar_guide_prerequisites
                       LEFT JOIN user_grammar_guide_progress AS prerequisite_progress
                         ON prerequisite_progress.guide_key = grammar_guide_prerequisites.prerequisite_guide_key
                       WHERE grammar_guide_prerequisites.guide_key = grammar_guides.key
                         AND prerequisite_progress.guide_key IS NULL
                   )"""
            ).fetchall()
        except sqlite3.OperationalError:
            sentence_guide_rows = []
        for surface, key, kind, title, summary, examples_json, seen in sentence_guide_rows:
            sentence_guides_by_surface[surface].append({
                "key": key, "kind": kind, "title": title, "summary": summary,
                "examples": [{"finnish": finnish, "english": english} for finnish, english in json.loads(examples_json)],
                "seen": bool(seen), "sentence_specific": True,
            })
        try:
            note_rows = connection.execute(
                """SELECT sentences.finnish, sentence_notes.key, sentence_notes.guide_key,
                          sentence_notes.title, sentence_notes.summary, sentence_notes.details_markdown
                   FROM sentence_notes
                   JOIN sentences ON sentences.id = sentence_notes.sentence_id
                   JOIN user_grammar_guide_progress ON user_grammar_guide_progress.guide_key = sentence_notes.guide_key"""
            ).fetchall()
        except sqlite3.OperationalError:
            note_rows = []
        for finnish, key, guide_key, title, summary, details_markdown in note_rows:
            sentence_notes_by_finnish[finnish].append({
                "key": key, "guide_key": guide_key, "title": title,
                "summary": summary, "details_markdown": details_markdown,
            })
        has_learning_sets = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'learning_sets'"
        ).fetchone() is not None
        active_rows = connection.execute(
            """SELECT vocabulary.finnish FROM user_active_learning_set AS active_learning_set
               JOIN learning_set_words ON learning_set_words.set_key = active_learning_set.set_key
               JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id
               WHERE active_learning_set.singleton = 1
                 AND (NOT EXISTS (SELECT 1 FROM user_active_learning_path)
                      OR EXISTS (SELECT 1 FROM learning_paths AS active_path_content
                                 JOIN user_active_learning_path AS active_path
                                   ON active_path.singleton = 1
                                WHERE active_path_content.key = active_path.path_key))
               UNION
               SELECT word_forms.form FROM user_active_learning_set AS active_learning_set
               JOIN learning_set_words ON learning_set_words.set_key = active_learning_set.set_key
               JOIN word_forms ON word_forms.vocabulary_id = learning_set_words.vocabulary_id
               WHERE active_learning_set.singleton = 1
                 AND (NOT EXISTS (SELECT 1 FROM user_active_learning_path)
                      OR EXISTS (SELECT 1 FROM learning_paths AS active_path_content
                                 JOIN user_active_learning_path AS active_path
                                   ON active_path.singleton = 1
                                WHERE active_path_content.key = active_path.path_key))"""
        ).fetchall() if has_learning_sets else []
        active_learning_set_tokens = {
            token for (surface,) in active_rows if surface and (token := _single_token(surface)) is not None
        }
        surfaces = list(dict.fromkeys([*recent_surfaces, *active_learning_set_tokens, *eligible_spoken_surfaces]))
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
                """SELECT user_card_progress.base_word FROM user_card_progress
                   JOIN vocabulary ON vocabulary.finnish = user_card_progress.base_word
                   WHERE user_card_progress.card_type = 'vocabulary'
                     AND user_card_progress.target_form = ''
                     AND user_card_progress.score = 3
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
            guides = [
                guide
                for token in sentence_token_sets[sentence_id]
                for guide_map in (spoken_guides_by_surface, sentence_guides_by_surface)
                for guide in guide_map.get(token, [])
            ]
            deduplicated_guides = list({str(guide["key"]): guide for guide in guides}.values())
            result.append({
                "finnish": finnish,
                "graph_segments": _sentence_graph_segments(finnish, word_graph_sources),
                "english_translations": translations,
                "grammar_guides": deduplicated_guides,
                "sentence_notes": sentence_notes_by_finnish.get(finnish, []),
                "guidance": sentence_guidance(deduplicated_guides, sentence_notes_by_finnish.get(finnish, [])),
            })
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


def _has_recognized_question_particle(sentence: str, known_stems: set[str]) -> bool:
    return any(
        len(token) > 2 and token.endswith(("ko", "kö")) and token[:-2] in known_stems
        for token in tokens(sentence)
    )


def _card_journey_explanation(card: Candidate, summary: dict[str, object]) -> dict[str, str]:
    if card.focus_requested_at is not None:
        role = "focus"
        reason = "You marked this word as a focus word, so it is being brought into practice now."
    elif card.score == 0:
        role = "new"
        reason = "This is a new card that is available in your current learning journey."
    elif card.score == 3:
        role = "reinforcement"
        reason = "You have already mastered this card, so it is returning for reinforcement."
    else:
        role = "review"
        reason = "This card is still in progress, so it is returning for another repetition."
    if card.card_type == "word_form":
        family = next(
            (family for wave in grammar_waves() for family in wave.families if card.target_form in family.form_keys),
            None,
        )
        family_label = grammar_family_label(family.key) if family is not None else "this grammar family"
        reason += f" Its base word is mastered, and {family_label.lower()} is open with enough answer options to practise."
    return {
        "mode_label": str(summary["mode_label"]),
        "scope_label": str(summary["scope_label"]),
        "role": role,
        "reason": reason,
    }


def build_batch_plan(content_path: Path, progress_path: Path, batch_size: int, rng: random.Random | None = None) -> BatchBuild:
    rng = rng or random.Random()
    vocabulary, quizzable_vocabulary, forms, unlocked_forms, token_families, mastered_families, candidates, prior_base_due, active_path_base_cadence = _load_content(content_path, progress_path)
    questions: list[dict[str, object]] = []
    grammar_focus_family: str | None = None
    grammar_focus_update: tuple[str, str, int, tuple[str, ...]] | None = None
    if active_path_base_cadence is not None:
        grammar_focus_family, grammar_focus_update = _resolve_path_grammar_focus(
            progress_path, active_path_base_cadence[0], candidates,
        )
    selected_cards = select_candidates(
        candidates, batch_size, rng, prior_base_due=prior_base_due,
        path_wide_form_admission=active_path_base_cadence is not None,
        grammar_focus_family=grammar_focus_family,
    )
    eligible_new_form_keys = frozenset(
        (card.base_word, card.target_form)
        for card in candidates
        if card.card_type == "word_form"
        and card.score == 0
        and card.last_practiced_at is None
        and card.form_introduced_at is None
    )
    introduced_new_form_keys = frozenset(
        (card.base_word, card.target_form)
        for card in selected_cards
        if (card.base_word, card.target_form) in eligible_new_form_keys
    )
    journey_summary = get_learning_journey_summary(content_path, progress_path)
    question_particle_stems = {
        token
        for word in vocabulary
        if (token := _single_token(word)) is not None
    }
    question_particle_stems.update(
        token
        for form_cards in forms.values()
        for form_card in form_cards
        if (token := _single_token(form_card.form)) is not None
    )
    with open_connection(content_path) as connection:
        grammar_guides: dict[str, list[dict[str, object]]] = {}
        government_surfaces: dict[str, set[str]] = {}
        imperative_surfaces: dict[str, set[str]] = {}
        imperative_guides: dict[str, dict[str, object]] = {}
        possessive_surfaces: dict[str, set[str]] = {}
        possessive_guides: dict[str, dict[str, object]] = {}
        sentence_surfaces: dict[str, set[str]] = {}
        sentence_guides: dict[str, dict[str, object]] = {}
        negative_imperative_surfaces: set[str] = set()
        question_particle_guides: list[dict[str, object]] = []
        sentence_notes_by_finnish: dict[str, list[dict[str, object]]] = defaultdict(list)
        learning_landmarks: list[dict[str, object]] = []
        word_graph_sources: dict[str, str] = {}
        try:
            word_graph_sources = {
                source_casefold: source
                for source, source_casefold in connection.execute(
                    "SELECT source, source_casefold FROM word_graph_edges GROUP BY source_casefold"
                )
            }
        except sqlite3.OperationalError:
            pass
        try:
            attach_user_progress(connection, progress_path)
            guide_rows = connection.execute(
                """SELECT grammar_guides.key, grammar_guides.kind, grammar_guide_triggers.target_form, grammar_guides.title,
                          grammar_guides.summary, grammar_guides.examples_json,
                          grammar_guide_progress.guide_key IS NOT NULL, vocabulary.finnish
                   FROM grammar_guides
                   JOIN grammar_guide_triggers ON grammar_guide_triggers.guide_key = grammar_guides.key
                   LEFT JOIN user_grammar_guide_progress AS grammar_guide_progress
                     ON grammar_guide_progress.guide_key = grammar_guides.key
                   LEFT JOIN grammar_guide_words ON grammar_guide_words.guide_key = grammar_guides.key
                   LEFT JOIN vocabulary ON vocabulary.id = grammar_guide_words.vocabulary_id
                   WHERE NOT EXISTS (
                       SELECT 1
                       FROM grammar_guide_prerequisites
                       LEFT JOIN user_grammar_guide_progress AS prerequisite_progress
                         ON prerequisite_progress.guide_key = grammar_guide_prerequisites.prerequisite_guide_key
                       WHERE grammar_guide_prerequisites.guide_key = grammar_guides.key
                         AND prerequisite_progress.guide_key IS NULL
                   )
                   ORDER BY grammar_guide_triggers.target_form,
                            CASE grammar_guides.kind WHEN 'form' THEN 0 ELSE 1 END,
                            grammar_guides.key"""
            ).fetchall()
            guides_by_form_and_key: dict[tuple[str, str], dict[str, object]] = {}
            for key, kind, target_form, title, summary, examples_json, seen, target_word in guide_rows:
                guide = guides_by_form_and_key.setdefault((target_form, key), {
                    "key": key, "kind": kind, "title": title, "summary": summary,
                    "examples": [{"finnish": finnish, "english": english} for finnish, english in json.loads(examples_json)],
                    "seen": bool(seen), "target_words": set(),
                })
                if target_word is not None:
                    guide["target_words"].add(target_word)
            for (target_form, _), guide in guides_by_form_and_key.items():
                grammar_guides.setdefault(target_form, []).append(guide)
            for key, surface in connection.execute("SELECT guide_key, surface FROM grammar_guide_government_surfaces"):
                government_surfaces.setdefault(key, set()).add(surface)
            for key, title, summary, examples_json, seen, surface in connection.execute(
                """SELECT grammar_guides.key, grammar_guides.title, grammar_guides.summary, grammar_guides.examples_json,
                          grammar_guide_progress.guide_key IS NOT NULL, grammar_guide_imperative_surfaces.surface
                   FROM grammar_guides JOIN grammar_guide_imperative_surfaces ON grammar_guide_imperative_surfaces.guide_key = grammar_guides.key
                   LEFT JOIN user_grammar_guide_progress AS grammar_guide_progress ON grammar_guide_progress.guide_key = grammar_guides.key"""
            ):
                imperative_surfaces.setdefault(key, set()).add(surface)
                imperative_guides[key] = {"key": key, "kind": "awareness", "title": title, "summary": summary, "examples": [{"finnish": a, "english": b} for a,b in json.loads(examples_json)], "seen": bool(seen), "sentence_specific": True}
            for key, title, summary, examples_json, seen, surface in connection.execute(
                """SELECT grammar_guides.key, grammar_guides.title, grammar_guides.summary, grammar_guides.examples_json,
                          grammar_guide_progress.guide_key IS NOT NULL, grammar_guide_possessive_surfaces.surface
                   FROM grammar_guides JOIN grammar_guide_possessive_surfaces ON grammar_guide_possessive_surfaces.guide_key = grammar_guides.key
                   LEFT JOIN user_grammar_guide_progress AS grammar_guide_progress ON grammar_guide_progress.guide_key = grammar_guides.key"""
            ):
                possessive_surfaces.setdefault(key, set()).add(surface)
                possessive_guides[key] = {"key": key, "kind": "awareness", "title": title, "summary": summary, "examples": [{"finnish": a, "english": b} for a,b in json.loads(examples_json)], "seen": bool(seen), "sentence_specific": True}
            for key, title, summary, examples_json, seen in connection.execute(
                """SELECT grammar_guides.key, grammar_guides.title, grammar_guides.summary, grammar_guides.examples_json,
                          grammar_guide_progress.guide_key IS NOT NULL
                   FROM grammar_guides
                   LEFT JOIN user_grammar_guide_progress AS grammar_guide_progress ON grammar_guide_progress.guide_key = grammar_guides.key
                   WHERE grammar_guides.sentence_trigger = 'question-particle'
                   ORDER BY grammar_guides.key"""
            ):
                question_particle_guides.append({"key": key, "kind": "awareness", "title": title, "summary": summary, "examples": [{"finnish": a, "english": b} for a, b in json.loads(examples_json)], "seen": bool(seen), "sentence_specific": True})
            for key, title, summary, examples_json, seen, surface in connection.execute(
                """SELECT grammar_guides.key, grammar_guides.title, grammar_guides.summary, grammar_guides.examples_json,
                          grammar_guide_progress.guide_key IS NOT NULL, grammar_guide_sentence_surfaces.surface
                   FROM grammar_guide_sentence_surfaces
                   JOIN grammar_guides ON grammar_guides.key = grammar_guide_sentence_surfaces.guide_key
                   LEFT JOIN user_grammar_guide_progress AS grammar_guide_progress
                     ON grammar_guide_progress.guide_key = grammar_guides.key
                   WHERE NOT EXISTS (
                       SELECT 1
                       FROM grammar_guide_prerequisites
                       LEFT JOIN user_grammar_guide_progress AS prerequisite_progress
                         ON prerequisite_progress.guide_key = grammar_guide_prerequisites.prerequisite_guide_key
                       WHERE grammar_guide_prerequisites.guide_key = grammar_guides.key
                         AND prerequisite_progress.guide_key IS NULL
                   )"""
            ):
                sentence_surfaces.setdefault(key, set()).add(surface)
                sentence_guides[key] = {"key": key, "kind": "awareness", "title": title, "summary": summary, "examples": [{"finnish": a, "english": b} for a, b in json.loads(examples_json)], "seen": bool(seen), "sentence_specific": True}
            negative_imperative_surfaces = {
                surface
                for surface, in connection.execute(
                    """SELECT grammar_guide_sentence_surfaces.surface
                       FROM grammar_guide_sentence_surfaces
                       JOIN grammar_guides ON grammar_guides.key = grammar_guide_sentence_surfaces.guide_key
                       WHERE grammar_guides.sentence_trigger = 'negative-imperative'"""
                )
            }
            for finnish, key, guide_key, title, summary, details_markdown in connection.execute(
                """SELECT sentences.finnish, sentence_notes.key, sentence_notes.guide_key,
                          sentence_notes.title, sentence_notes.summary, sentence_notes.details_markdown
                   FROM sentence_notes
                   JOIN sentences ON sentences.id = sentence_notes.sentence_id
                   JOIN user_grammar_guide_progress ON user_grammar_guide_progress.guide_key = sentence_notes.guide_key"""
            ):
                sentence_notes_by_finnish[finnish].append({
                    "key": key, "guide_key": guide_key, "title": title,
                    "summary": summary, "details_markdown": details_markdown,
                })
            landmark_rows = connection.execute(
                """SELECT learning_landmarks.key, learning_landmarks.target_type, learning_landmarks.target_key,
                          learning_landmarks.title, learning_landmarks.summary, learning_landmarks.examples_json,
                          learning_landmark_progress.landmark_key IS NOT NULL
                   FROM learning_landmarks
                   LEFT JOIN user_learning_landmark_progress AS learning_landmark_progress ON learning_landmark_progress.landmark_key = learning_landmarks.key
                   WHERE (learning_landmarks.target_type = 'path' AND learning_landmarks.target_key = (SELECT path_key FROM user_active_learning_path WHERE singleton = 1))
                      OR (learning_landmarks.target_type = 'set' AND learning_landmarks.target_key = (SELECT set_key FROM user_active_learning_set WHERE singleton = 1))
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
            sentence_surfaces = {}
            sentence_guides = {}
            negative_imperative_surfaces = set()
            question_particle_guides = []
            sentence_notes_by_finnish = defaultdict(list)
            learning_landmarks = []
        for card in selected_cards:
            source_sentence: str | None = None
            card_surface = card.base_word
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
                card_surface = form_card.form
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
                        source_sentence = sentence
                        prompt = blank_form(sentence, form_card.form)
                        hint = None
            guides = [
                {key: value for key, value in guide.items() if key != "target_words"}
                for guide in grammar_guides.get(card.target_form, [])
                if guide["key"] not in government_surfaces
                and (not guide["target_words"] or card.base_word in guide["target_words"])
            ]
            if card.score == 3 and hint is None:
                matching_government_guides = _government_guide_keys(prompt, government_surfaces)
                guides.extend({**guide, "sentence_specific": True} for guide in grammar_guides.get(card.target_form, []) if guide["key"] in matching_government_guides)
                if not any(matches_form(prompt, surface) for surface in negative_imperative_surfaces):
                    guides.extend(imperative_guides[key] for key in _government_guide_keys(prompt, imperative_surfaces))
                guides.extend(possessive_guides[key] for key in _government_guide_keys(prompt, possessive_surfaces))
                guides.extend(sentence_guides[key] for key, surfaces in sentence_surfaces.items() if any(matches_form(prompt, surface) for surface in surfaces))
                if _has_recognized_question_particle(prompt, question_particle_stems):
                    guides.extend(question_particle_guides)
            notes = sentence_notes_by_finnish.get(source_sentence, [])
            questions.append({"question_id": str(uuid.uuid4()), "card": {"type": card.card_type, "base_word": card.base_word, "target_form": card.target_form}, "score": card.score, "prompt": prompt, "hint": hint, "english_translations": english_translations, "options": options, "correct_option_id": correct_id, "grammar_guides": guides, "sentence_notes": notes, "learning_landmarks": learning_landmarks, "guidance": card_guidance(guides, notes, learning_landmarks, card.score), "journey_explanation": _card_journey_explanation(card, journey_summary), "word_graph_source": word_graph_sources.get(card_surface.casefold())})
    consume_focus_words(progress_path, [
        card.base_word for card in selected_cards
        if card.card_type == "vocabulary" and card.focus_requested_at is not None
    ])
    return BatchBuild(questions, eligible_new_form_keys, introduced_new_form_keys, active_path_base_cadence, grammar_focus_update)


def build_batch(content_path: Path, progress_path: Path, batch_size: int, rng: random.Random | None = None) -> list[dict[str, object]]:
    return build_batch_plan(content_path, progress_path, batch_size, rng).questions
