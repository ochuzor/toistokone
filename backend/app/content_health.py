from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Mapping
import json
import sqlite3
from pathlib import Path

from .sentences import matches_form, tokens
from .journey import MINIMUM_COMPATIBLE_WORDS, grammar_family_label, grammar_waves
from ..sqlite import open_connection


@dataclass(frozen=True)
class FormHealthFinding:
    base_word: str
    form: str
    prompt_label: str
    sentence_count: int
    priority_reason: str


@dataclass(frozen=True)
class WordHealthFinding:
    word: str
    priority_reason: str


@dataclass(frozen=True)
class SentenceHealthFinding:
    finnish: str
    english_translations: list[str]
    priority_reason: str


@dataclass(frozen=True)
class ContentHealth:
    missing_profiles: list[WordHealthFinding]
    base_without_sentences: list[WordHealthFinding]
    under_supported_forms: list[FormHealthFinding]
    untracked_sentences: list[SentenceHealthFinding]

    def summary(self) -> dict[str, int]:
        return {
            "missing_profiles": len(self.missing_profiles),
            "base_without_sentences": len(self.base_without_sentences),
            "under_supported_forms": len(self.under_supported_forms),
            "untracked_sentences": len(self.untracked_sentences),
        }


@dataclass(frozen=True)
class LearningPathReadiness:
    key: str
    title: str
    reachable_families: list[str]
    missing_profiles: list[str]
    base_without_sentences: list[str]
    blocked_families: list[tuple[str, int]]
    under_supported_forms: list[FormHealthFinding]

    @property
    def warning_count(self) -> int:
        return len(self.missing_profiles) + len(self.base_without_sentences) + len(self.blocked_families) + len(self.under_supported_forms)


class SentenceSupportIndex:
    """Reusable token and exact-surface support lookup for one import."""

    def __init__(self, sentences: Mapping[str, list[str]]) -> None:
        self.tokens_by_sentence = {sentence: tokens(sentence) for sentence in sentences}
        sentences_by_token: dict[str, set[str]] = defaultdict(set)
        for sentence, sentence_tokens in self.tokens_by_sentence.items():
            for token in sentence_tokens:
                sentences_by_token[token].add(sentence)
        self.sentences_by_token = {token: frozenset(matches) for token, matches in sentences_by_token.items()}
        self._surface_matches: dict[str, frozenset[str]] = {}

    def supporting_sentences(self, surface: str) -> frozenset[str]:
        token = _single_token(surface)
        if token is not None:
            return self.sentences_by_token.get(token, frozenset())
        if surface not in self._surface_matches:
            surface_tokens = tokens(surface)
            candidate_sets = [self.sentences_by_token.get(token) for token in surface_tokens]
            if not candidate_sets or any(matches is None for matches in candidate_sets):
                self._surface_matches[surface] = frozenset()
                return self._surface_matches[surface]
            candidates = set(min(candidate_sets, key=len))
            for matches in candidate_sets:
                candidates.intersection_update(matches)
                if not candidates:
                    break
            self._surface_matches[surface] = frozenset(
                sentence for sentence in candidates if matches_form(sentence, surface)
            )
        return self._surface_matches[surface]


def analyze_learning_path_readiness(
    paths: Iterable[tuple[str, str, tuple[str, ...], tuple[int, ...]]],
    forms: Iterable[tuple[str, str, str, str]], sentences: Mapping[str, list[str]],
    sentence_support: SentenceSupportIndex | None = None,
) -> list[LearningPathReadiness]:
    """Assess only form cards that a fully progressed path could introduce."""
    form_rows = list(forms)
    forms_by_word: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
    for base_word, card_key, form, prompt_label in form_rows:
        forms_by_word[base_word].append((card_key, form, prompt_label))
    sentence_support = sentence_support or SentenceSupportIndex(sentences)
    support_counts: dict[str, int] = {}

    def support_count(surface: str) -> int:
        if surface not in support_counts:
            support_counts[surface] = len(sentence_support.supporting_sentences(surface))
        return support_counts[surface]

    results: list[LearningPathReadiness] = []
    for key, title, words, thresholds in paths:
        word_set = set(words)
        available_keys: set[str] = set()
        reachable_families: list[str] = []
        blocked_families: list[tuple[str, int]] = []
        for wave in grammar_waves(thresholds):
            if len(word_set) < wave.threshold:
                continue
            for family in wave.families:
                compatible = sum(bool({card_key for card_key, _, _ in forms_by_word[word]}.intersection(family.form_keys)) for word in word_set)
                if compatible >= MINIMUM_COMPATIBLE_WORDS:
                    available_keys.update(family.form_keys)
                    reachable_families.append(grammar_family_label(family.key))
                elif compatible:
                    blocked_families.append((grammar_family_label(family.key), compatible))
        missing_profiles = sorted(word for word in word_set if not forms_by_word[word])
        base_without_sentences = sorted(word for word in word_set if not support_count(word))
        under_supported_forms = sorted(
            (
                FormHealthFinding(base_word, form, prompt_label, support_count(form), "Path-reachable form")
                for base_word in word_set
                for card_key, form, prompt_label in forms_by_word[base_word]
                if card_key in available_keys and support_count(form) < 2
            ),
            key=lambda finding: (finding.base_word.casefold(), finding.form.casefold()),
        )
        results.append(LearningPathReadiness(
            key, title, reachable_families, missing_profiles, base_without_sentences,
            blocked_families, under_supported_forms,
        ))
    return results


@dataclass(frozen=True)
class PriorityContext:
    focus_words: set[str]
    last_practised: Mapping[str, str]
    frequency_ranks: Mapping[str, int]


def _priority_context(progress_path: Path | None, frequency_ranks: Mapping[str, int] | None, user_id: int = 1) -> PriorityContext:
    focus_words: set[str] = set()
    last_practised: dict[str, str] = {}
    if progress_path and progress_path.exists():
        try:
            with open_connection(f"file:{progress_path}?mode=ro", uri=True) as connection:
                focus_words = {word for word, in connection.execute("SELECT base_word FROM focus_vocabulary WHERE user_id = ?", (user_id,))}
                last_practised = {
                    word: practiced_at
                    for word, practiced_at in connection.execute(
                        """SELECT base_word, MAX(last_practiced_at)
                           FROM card_progress
                           WHERE user_id = ? AND last_practiced_at IS NOT NULL
                           GROUP BY base_word"""
                    , (user_id,))
                }
        except sqlite3.Error:
            pass
    return PriorityContext(focus_words, last_practised, frequency_ranks or {})


def _frequency_rank(context: PriorityContext, base_word: str, surface: str | None = None) -> int | None:
    if surface:
        rank = context.frequency_ranks.get(surface.casefold())
        if rank is not None:
            return rank
    return context.frequency_ranks.get(base_word.casefold())


def _coverage_priority(context: PriorityContext, base_word: str, surface: str | None = None) -> tuple[tuple[object, ...], str]:
    if base_word in context.focus_words:
        return ((0, 0, 0, base_word.casefold(), (surface or "").casefold()), "Focus word")
    practiced_at = context.last_practised.get(base_word)
    if practiced_at:
        try:
            recency = -datetime.fromisoformat(practiced_at).timestamp()
        except ValueError:
            recency = 0.0
        return ((1, recency, 0, base_word.casefold(), (surface or "").casefold()), "Practised recently")
    rank = _frequency_rank(context, base_word, surface)
    if rank is not None:
        return ((2, 0, rank, base_word.casefold(), (surface or "").casefold()), f"Frequency rank #{rank}")
    return ((3, 0, 0, base_word.casefold(), (surface or "").casefold()), "No frequency rank")


def _sentence_priority(context: PriorityContext, sentence: str) -> tuple[tuple[object, ...], str]:
    sentence_tokens = tokens(sentence)
    token_count = len(sentence_tokens)
    ranks = [context.frequency_ranks.get(token) for token in sentence_tokens]
    missing_count = sum(rank is None for rank in ranks)
    least_common_rank = max((rank for rank in ranks if rank is not None), default=float("inf"))
    key = (missing_count, least_common_rank, token_count, sentence.casefold())
    word_label = "word" if token_count == 1 else "words"
    if missing_count:
        return key, f"{token_count} {word_label} · {missing_count} outside frequency list"
    return key, f"{token_count} {word_label} · least-common word rank #{least_common_rank}"


def _single_token(value: str) -> str | None:
    value_tokens = tokens(value)
    if len(value_tokens) != 1:
        return None
    token = next(iter(value_tokens))
    return token if token == value.casefold() else None


def _has_recognized_question_particle(sentence_tokens: set[str], tracked_tokens: set[str]) -> bool:
    return any(
        len(token) > 2
        and token.endswith(("ko", "kö"))
        and token[:-2] in tracked_tokens
        for token in sentence_tokens
    )


def analyze_content_health(
    vocabulary: Iterable[str],
    forms: Iterable[tuple[str, str, str]],
    sentences: Mapping[str, list[str]],
    *,
    recognized_surfaces: Iterable[str] = (),
    recognize_question_particles: bool = False,
    progress_path: Path | None = None,
    user_id: int = 1,
    frequency_ranks: Mapping[str, int] | None = None,
    sentence_support: SentenceSupportIndex | None = None,
) -> ContentHealth:
    vocabulary_words = list(vocabulary)
    form_rows = list(forms)
    priority_context = _priority_context(progress_path, frequency_ranks, user_id)
    sentence_support = sentence_support or SentenceSupportIndex(sentences)
    sentence_tokens = sentence_support.tokens_by_sentence

    tracked_surfaces = [*vocabulary_words, *(form for _, form, _ in form_rows), *recognized_surfaces]
    tracked_tokens = {token for surface in tracked_surfaces if (token := _single_token(surface)) is not None}

    supported_by_surface = {surface: sentence_support.supporting_sentences(surface) for surface in set(tracked_surfaces)}
    form_bases = {base_word for base_word, _, _ in form_rows}
    word_priorities = {word: _coverage_priority(priority_context, word) for word in vocabulary_words}
    missing_profiles = [
        finding for _, finding in sorted(
            ((word_priorities[word][0], WordHealthFinding(word, word_priorities[word][1])) for word in vocabulary_words if word not in form_bases),
            key=lambda item: item[0],
        )
    ]
    base_without_sentences = [
        finding for _, finding in sorted(
            ((word_priorities[word][0], WordHealthFinding(word, word_priorities[word][1])) for word in vocabulary_words if not supported_by_surface[word]),
            key=lambda item: item[0],
        )
    ]
    prioritized_forms = []
    for base_word, form, prompt_label in form_rows:
        sentence_count = len(supported_by_surface[form])
        if sentence_count >= 2:
            continue
        priority_key, priority_reason = _coverage_priority(priority_context, base_word, form)
        prioritized_forms.append((priority_key, FormHealthFinding(base_word, form, prompt_label, sentence_count, priority_reason)))
    under_supported_forms = [finding for _, finding in sorted(prioritized_forms, key=lambda item: item[0])]
    tracked_sentences = set().union(*supported_by_surface.values()) if supported_by_surface else set()
    if recognize_question_particles:
        tracked_sentences.update(
            sentence
            for sentence, sentence_token_set in sentence_tokens.items()
            if _has_recognized_question_particle(sentence_token_set, tracked_tokens)
        )
    prioritized_sentences = []
    for sentence, translations in sentences.items():
        if sentence in tracked_sentences:
            continue
        priority_key, priority_reason = _sentence_priority(priority_context, sentence)
        prioritized_sentences.append((priority_key, SentenceHealthFinding(sentence, list(translations), priority_reason)))
    untracked_sentences = [finding for _, finding in sorted(prioritized_sentences, key=lambda item: item[0])]
    return ContentHealth(missing_profiles, base_without_sentences, under_supported_forms, untracked_sentences)


def get_content_health(content_path: Path, progress_path: Path | None = None, user_id: int = 1) -> ContentHealth:
    with open_connection(content_path) as connection:
        vocabulary = [word for word, in connection.execute("SELECT finnish FROM vocabulary ORDER BY id")]
        forms = list(connection.execute(
            """SELECT vocabulary.finnish, word_forms.form, word_forms.prompt_label
               FROM word_forms JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id
               ORDER BY word_forms.id"""
        ))
        recognized_surfaces = [
            surface
            for surface, in connection.execute("SELECT DISTINCT surface FROM grammar_guide_imperative_surfaces")
        ]
        recognized_surfaces.extend(
            surface
            for surface, in connection.execute("SELECT DISTINCT surface FROM grammar_guide_possessive_surfaces")
        )
        sentences: dict[str, list[str]] = {}
        for finnish, english in connection.execute(
            """SELECT sentences.finnish, sentence_translations.english
               FROM sentences JOIN sentence_translations ON sentence_translations.sentence_id = sentences.id
               ORDER BY sentences.id, sentence_translations.ordinal"""
        ):
            sentences.setdefault(finnish, []).append(english)
        frequency_ranks = {token: rank for token, rank in connection.execute(
            "SELECT token_casefold, frequency_rank FROM frequency_words"
        )}
        recognize_question_particles = connection.execute(
            "SELECT 1 FROM grammar_guides WHERE key = 'question-particle'"
        ).fetchone() is not None
    return analyze_content_health(
        vocabulary,
        forms,
        sentences,
        recognized_surfaces=recognized_surfaces,
        recognize_question_particles=recognize_question_particles,
        progress_path=progress_path, user_id=user_id,
        frequency_ranks=frequency_ranks,
    )


_CONTENT_HEALTH_CATEGORIES = ("missing_profiles", "base_without_sentences", "under_supported_forms", "untracked_sentences")


def get_stored_content_health_category(
    content_path: Path, category: str, progress_path: Path | None = None, user_id: int = 1,
) -> tuple[dict[str, int], list[WordHealthFinding | FormHealthFinding | SentenceHealthFinding]]:
    """Read and prioritize one stored category without loading unrelated findings."""
    if category not in _CONTENT_HEALTH_CATEGORIES:
        raise ValueError(f"unknown Content Health category: {category}")
    with open_connection(content_path) as connection:
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'content_health_findings'").fetchone() is None:
            raise LookupError("Content Health has not been generated for this content database; rerun the import pipeline.")
        counts = dict(connection.execute("SELECT category, COUNT(*) FROM content_health_findings GROUP BY category"))
        frequency_ranks = {token: rank for token, rank in connection.execute("SELECT token_casefold, frequency_rank FROM frequency_words")}
        rows = connection.execute(
            "SELECT word, base_word, form, prompt_label, sentence_count, finnish, english_translations_json FROM content_health_findings WHERE category = ? ORDER BY ordinal",
            (category,),
        ).fetchall()
    summary = {name: counts.get(name, 0) for name in _CONTENT_HEALTH_CATEGORIES}
    context = _priority_context(progress_path, frequency_ranks, user_id)
    if category in {"missing_profiles", "base_without_sentences"}:
        prioritized = []
        for word, *_ in rows:
            priority_key, priority_reason = _coverage_priority(context, word)
            prioritized.append((priority_key, WordHealthFinding(word, priority_reason)))
    elif category == "under_supported_forms":
        prioritized = []
        for _, base_word, form, prompt_label, sentence_count, _, _ in rows:
            priority_key, priority_reason = _coverage_priority(context, base_word, form)
            prioritized.append((priority_key, FormHealthFinding(base_word, form, prompt_label, sentence_count, priority_reason)))
    else:
        prioritized = []
        for _, _, _, _, _, finnish, translations in rows:
            priority_key, priority_reason = _sentence_priority(context, finnish)
            prioritized.append((priority_key, SentenceHealthFinding(finnish, json.loads(translations or "[]"), priority_reason)))
    return summary, [finding for _, finding in sorted(prioritized, key=lambda item: item[0])]


def get_stored_content_health(content_path: Path, progress_path: Path | None = None, user_id: int = 1) -> ContentHealth:
    with open_connection(content_path) as connection:
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'content_health_findings'").fetchone() is None:
            raise LookupError("Content Health has not been generated for this content database; rerun the import pipeline.")
        frequency_ranks = {token: rank for token, rank in connection.execute("SELECT token_casefold, frequency_rank FROM frequency_words")}
        rows = connection.execute("SELECT category, word, base_word, form, prompt_label, sentence_count, finnish, english_translations_json FROM content_health_findings ORDER BY category, ordinal").fetchall()
    context = _priority_context(progress_path, frequency_ranks, user_id)
    missing = [WordHealthFinding(word, _coverage_priority(context, word)[1]) for category, word, *_ in rows if category == "missing_profiles"]
    missing.sort(key=lambda item: _coverage_priority(context, item.word)[0])
    bases = [WordHealthFinding(word, _coverage_priority(context, word)[1]) for category, word, *_ in rows if category == "base_without_sentences"]
    bases.sort(key=lambda item: _coverage_priority(context, item.word)[0])
    forms = [FormHealthFinding(base_word, form, prompt_label, sentence_count, _coverage_priority(context, base_word, form)[1]) for category, _, base_word, form, prompt_label, sentence_count, _, _ in rows if category == "under_supported_forms"]
    forms.sort(key=lambda item: _coverage_priority(context, item.base_word, item.form)[0])
    sentences = [SentenceHealthFinding(finnish, json.loads(translations or "[]"), _sentence_priority(context, finnish)[1]) for category, _, _, _, _, _, finnish, translations in rows if category == "untracked_sentences"]
    sentences.sort(key=lambda item: _sentence_priority(context, item.finnish)[0])
    return ContentHealth(missing, bases, forms, sentences)


def get_learning_path_readiness(content_path: Path) -> list[LearningPathReadiness]:
    with open_connection(content_path) as connection:
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'learning_path_readiness'").fetchone() is None:
            raise LookupError("Learning-path readiness has not been generated for this content database; rerun the import pipeline.")
        paths = connection.execute("SELECT learning_paths.key, learning_paths.title, reachable_families_json, missing_profiles_json, base_without_sentences_json, blocked_families_json FROM learning_paths JOIN learning_path_readiness ON learning_path_readiness.path_key = learning_paths.key ORDER BY learning_paths.title COLLATE NOCASE, learning_paths.key").fetchall()
        forms_by_path: dict[str, list[FormHealthFinding]] = defaultdict(list)
        for path_key, base_word, form, prompt_label, sentence_count in connection.execute("SELECT path_key, base_word, form, prompt_label, sentence_count FROM learning_path_readiness_forms ORDER BY path_key, ordinal"):
            forms_by_path[path_key].append(FormHealthFinding(base_word, form, prompt_label, sentence_count, "Path-reachable form"))
    return [LearningPathReadiness(key, title, json.loads(families), json.loads(missing), json.loads(bases), [tuple(item) for item in json.loads(blocked)], forms_by_path[key]) for key, title, families, missing, bases, blocked in paths]
