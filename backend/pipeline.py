from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import sys
import tempfile
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from backend.app.config import PROJECT_ROOT
from backend.app.content_health import ContentHealth, LearningPathReadiness, SentenceSupportIndex, analyze_content_health, analyze_learning_path_readiness
from backend.app.journey import DEFAULT_GRAMMAR_THRESHOLDS, grammar_waves
from backend.app.sentences import tokens
from backend.kaikki import GeneratedForm, ensure_index, ensure_recommendation_index, generated_forms, government_verb_surfaces, imperative_verb_surfaces, negative_context_surfaces, possessive_form_surfaces, recommendation_lemmas
from backend.sqlite import open_connection


RECOMMENDATION_LEMMA_CANDIDATE_LIMIT = 100
MINIMUM_LEARNING_SET_WORDS = 10
LEARNING_SET_ID_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SENTENCE_GUIDE_TRIGGERS = frozenset({
    "imperative", "possessive", "spoken", "question-particle",
    "negative-conditional", "negative-passive", "negative-imperative",
})
SUPPORTED_GRAMMAR_GUIDE_FORMS = frozenset({
    "nominal:genitive",
    "nominal:partitive",
    "nominal:nominative-plural",
    "nominal:accusative",
    "nominal:partitive-plural",
    "nominal-plural:accusative",
    "nominal-plural:partitive",
    "nominal:inessive",
    "nominal:elative",
    "nominal:elative-plural",
    "nominal-plural:elative",
    "nominal:illative",
    "nominal:allative",
    "nominal:essive",
    "nominal:translative",
    "nominal:inessive-plural",
    "nominal:elative-plural",
    "nominal:illative-plural",
    "nominal:adessive-plural",
    "nominal:ablative-plural",
    "nominal:allative-plural",
    "verb:present-passive",
    "verb:present-1sg",
    "verb:present-2sg",
    "verb:present-3sg",
    "verb:conditional-1sg",
    "verb:conditional-2sg",
    "verb:conditional-3sg",
    "verb:conditional-1pl",
    "verb:conditional-2pl",
    "verb:conditional-3pl",
    "verb:negative-present-1sg",
    "verb:negative-present-2sg",
    "verb:negative-present-3sg",
    "verb:negative-present-1pl",
    "verb:negative-present-2pl",
    "verb:negative-present-3pl",
    "verb:negative-past-1sg",
    "verb:negative-past-2sg",
    "verb:negative-past-3sg",
    "verb:negative-past-1pl",
    "verb:negative-past-2pl",
    "verb:negative-past-3pl",
    "adjective:comparative",
    "adjective:superlative",
})
ProgressReporter = Callable[[str], None]


def _single_token(value: str) -> str | None:
    value_tokens = tokens(value)
    if len(value_tokens) != 1:
        return None
    token = next(iter(value_tokens))
    return token if token == value.casefold() else None


@dataclass
class ImportReport:
    dictionary_file_count: int = 0
    frequency_file_count: int = 0
    sentence_file_count: int = 0
    learning_set_file_count: int = 0
    learning_path_file_count: int = 0
    grammar_guide_file_count: int = 0
    sentence_note_file_count: int = 0
    learning_landmark_file_count: int = 0
    word_connection_file_count: int = 0
    reading_text_file_count: int = 0
    vocabulary_count: int = 0
    form_count: int = 0
    sentence_count: int = 0
    reading_text_count: int = 0
    translation_count: int = 0
    frequency_entry_count: int = 0
    duplicate_vocabulary_count: int = 0
    duplicate_sentence_count: int = 0
    duplicate_translation_count: int = 0
    kaikki_index_rebuilt: bool = False
    kaikki_locator_rebuilt: bool = False
    recommendation_lemma_index_rebuilt: bool = False
    missing_lexicon_profiles: list[str] = field(default_factory=list)
    form_alternatives: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    content_health: ContentHealth | None = None
    learning_set_coverage: list["LearningSetCoverage"] = field(default_factory=list)
    learning_path_readiness: list[LearningPathReadiness] = field(default_factory=list)
    fatal_errors: list[str] = field(default_factory=list)
    skipped_lines: list[str] = field(default_factory=list)

    def render(self, *, dry_run: bool) -> str:
        lines = [
            "# ToistoKone import report", "",
            f"**Mode:** {'dry run' if dry_run else 'normal'}", "",
            "## Import summary",
            f"- Dictionary files: {self.dictionary_file_count}", f"- Frequency files: {self.frequency_file_count}",
            f"- Sentence files: {self.sentence_file_count}", f"- Kaikki index rebuilt: {'yes' if self.kaikki_index_rebuilt else 'no'}",
            f"- Kaikki entry locator rebuilt: {'yes' if self.kaikki_locator_rebuilt else 'no'}",
            f"- Learning-set files: {self.learning_set_file_count}",
            f"- Learning-path files: {self.learning_path_file_count}",
            f"- Grammar-guide files: {self.grammar_guide_file_count}",
            f"- Sentence-note files: {self.sentence_note_file_count}",
            f"- Learning-landmark files: {self.learning_landmark_file_count}",
            f"- Word-connection files: {self.word_connection_file_count}",
            f"- Generated reading-text files: {self.reading_text_file_count}",
            f"- Recommendation lemma index rebuilt: {'yes' if self.recommendation_lemma_index_rebuilt else 'no'}",
            f"- Imported vocabulary: {self.vocabulary_count}", f"- Imported grammar forms: {self.form_count}",
            f"- Imported sentences: {self.sentence_count}", f"- Imported translations: {self.translation_count}",
            f"- Imported reading texts: {self.reading_text_count}",
            f"- Imported frequency entries: {self.frequency_entry_count}",
            f"- Duplicate vocabulary entries: {self.duplicate_vocabulary_count}",
            f"- Duplicate sentences: {self.duplicate_sentence_count}",
            f"- Duplicate translations: {self.duplicate_translation_count}",
            f"- Words without usable Kaikki profiles: {len(self.missing_lexicon_profiles)}",
            f"- Form slots with alternatives: {sum(len(slots) for slots in self.form_alternatives.values())}",
            f"- Errors: {len(self.fatal_errors)}", f"- Skipped lines: {len(self.skipped_lines)}",
        ]
        if self.content_health:
            summary = self.content_health.summary()
            lines.extend([
                "", "## Content health",
                f"- Words without usable Kaikki profiles: {summary['missing_profiles']}",
                f"- Base words without supporting sentences: {summary['base_without_sentences']}",
                f"- Form cards with fewer than two supporting sentences: {summary['under_supported_forms']}",
                f"- Sentences without tracked vocabulary or forms: {summary['untracked_sentences']}",
            ])
        if self.learning_set_coverage:
            lines.extend(["", "## Learning-set coverage"])
            lines.extend(
                f"- {coverage.title}: {coverage.word_count} words, {coverage.form_count} forms; "
                f"{coverage.words_without_sentences} words without sentences, "
                f"{coverage.forms_with_fewer_than_two_sentences} forms with fewer than two sentences"
                for coverage in self.learning_set_coverage
            )
        if self.learning_path_readiness:
            lines.extend(["", "## Learning path readiness"])
            for readiness in self.learning_path_readiness:
                lines.extend([
                    f"", f"### {readiness.title}",
                    f"- Reachable grammar families: {', '.join(readiness.reachable_families) or 'none'}",
                    f"- Warnings: {readiness.warning_count}",
                ])
                if readiness.missing_profiles:
                    lines.append(f"- Missing grammar profiles: {', '.join(readiness.missing_profiles)}")
                if readiness.base_without_sentences:
                    lines.append(f"- Base words without sentences: {', '.join(readiness.base_without_sentences)}")
                if readiness.blocked_families:
                    lines.extend(f"- {label}: only {compatible} of 5 compatible words" for label, compatible in readiness.blocked_families)
                if readiness.under_supported_forms:
                    lines.extend(
                        f"- {finding.base_word} → {finding.form}: {finding.prompt_label} ({finding.sentence_count} supporting sentences)"
                        for finding in readiness.under_supported_forms
                    )
        if self.form_alternatives:
            lines.extend(["", "## Alternative Kaikki forms (first candidate selected)"])
            for word in sorted(self.form_alternatives):
                lines.append(f"- {word}:")
                for slot, alternatives in sorted(self.form_alternatives[word].items()):
                    lines.append(f"  - {slot}: {' / '.join(alternatives)}")
        if self.content_health:
            if self.content_health.missing_profiles:
                lines.extend([
                    "", "## Words without usable Kaikki profiles",
                    *[f"- {finding.word} — {finding.priority_reason}" for finding in self.content_health.missing_profiles],
                ])
            if self.content_health.base_without_sentences:
                lines.extend([
                    "", "## Base words without supporting sentences",
                    *[f"- {finding.word} — {finding.priority_reason}" for finding in self.content_health.base_without_sentences],
                ])
            if self.content_health.under_supported_forms:
                lines.extend([
                    "", "## Form cards with fewer than two supporting sentences",
                    *[
                        f"- {finding.base_word} → {finding.form}: {finding.prompt_label} "
                        f"({finding.sentence_count}) — {finding.priority_reason}"
                        for finding in self.content_health.under_supported_forms
                    ],
                ])
            if self.content_health.untracked_sentences:
                lines.extend([
                    "", "## Sentences without tracked vocabulary or forms",
                    *[f"- {finding.finnish} — {finding.priority_reason}" for finding in self.content_health.untracked_sentences],
                ])
        if self.fatal_errors:
            lines.extend(["", "## Errors", *[f"- {error}" for error in self.fatal_errors]])
        if self.skipped_lines:
            lines.extend(["", "## Diagnostics", *[f"- {line}" for line in self.skipped_lines]])
        return "\n".join(lines) + "\n"


class ImportValidationError(RuntimeError):
    def __init__(self, report: ImportReport):
        super().__init__("content import validation failed")
        self.report = report


@dataclass
class ImportedContent:
    vocabulary: OrderedDict[str, list[str]]
    forms_only_words: set[str]
    forms: OrderedDict[str, list[GeneratedForm]]
    sentences: OrderedDict[str, list[str]]
    sentence_support: SentenceSupportIndex
    reading_texts: list["ReadingText"]
    frequency_words: OrderedDict[str, int]
    recommendation_lemmas: dict[str, str]
    learning_sets: list["LearningSet"]
    learning_paths: list["LearningPath"]
    grammar_guides: list["GrammarGuide"]
    sentence_notes: list["SentenceNote"]
    government_verb_surfaces: dict[str, set[str]]
    imperative_verb_surfaces: dict[str, set[str]]
    possessive_form_surfaces: dict[str, set[str]]
    negative_context_surfaces: dict[str, set[str]]
    spoken_mappings: dict[str, str]
    learning_landmarks: list["LearningLandmark"]
    word_connections: list["WordConnection"]
    report: ImportReport


@dataclass(frozen=True)
class LearningSet:
    key: str
    title: str
    words: tuple[str, ...]


@dataclass(frozen=True)
class ReadingText:
    key: str
    title: str
    paragraphs: tuple[tuple[str | None, str], ...]
    token_set: frozenset[str]
    learning_path_key: str | None = None
    difficulty: int | None = None
    source: str | None = None


@dataclass(frozen=True)
class LearningPath:
    key: str
    title: str
    learning_set_keys: tuple[str, ...]
    grammar_thresholds: tuple[int, ...]
    next_path_key: str | None


@dataclass(frozen=True)
class GrammarGuide:
    key: str
    kind: str
    trigger_forms: tuple[str, ...]
    title: str
    summary: str
    examples: tuple[tuple[str, str], ...]
    details_markdown: str
    government_lemmas: tuple[str, ...] = ()
    target_words: tuple[str, ...] = ()
    sentence_trigger: str | None = None
    prerequisite_guide_keys: tuple[str, ...] = ()


@dataclass(frozen=True)
class SentenceNote:
    key: str
    sentence: str
    guide_key: str
    title: str
    summary: str
    details_markdown: str


def _parse_spoken_mappings(root: Path, report: ImportReport) -> dict[str, str]:
    """Read manually curated kirjakieli-to-puhekieli token mappings."""
    path = root / "puhekieli" / "mappings.md"
    if not path.exists():
        return {}
    mappings: dict[str, str] = {}
    table_started = False
    for number, raw_line in _read_lines(path):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line == "| Kirjakieli | Puhekieli |":
            table_started = True
            continue
        if table_started and re.fullmatch(r"\|\s*:?-+:?\s*\|\s*:?-+:?\s*\|", line):
            continue
        if not table_started:
            continue
        if not (line.startswith("|") and line.endswith("|")):
            report.fatal_errors.append(f"{path}: line {number}: expected a '| Kirjakieli | Puhekieli |' row")
            continue
        cells = [cell.strip() for cell in line[1:-1].split("|")]
        if len(cells) != 2 or not all(cells):
            report.fatal_errors.append(f"{path}: line {number}: expected non-empty kirjakieli and puhekieli cells")
            continue
        standard, spoken = (cell.casefold() for cell in cells)
        if len(tokens(standard)) != 1 or len(tokens(spoken)) != 1:
            report.fatal_errors.append(f"{path}: line {number}: mappings must contain one Finnish token per cell")
        elif spoken in mappings:
            report.fatal_errors.append(f"{path}: line {number}: duplicate puhekieli surface '{spoken}'")
        else:
            mappings[spoken] = standard
    return mappings


@dataclass(frozen=True)
class LearningLandmark:
    key: str
    target_type: str
    target_key: str
    title: str
    summary: str
    examples: tuple[tuple[str, str], ...]
    details_markdown: str


@dataclass(frozen=True)
class WordConnection:
    key: str
    title: str
    kind: str
    edges: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class LearningSetCoverage:
    title: str
    word_count: int
    form_count: int
    words_without_sentences: int
    forms_with_fewer_than_two_sentences: int


def _read_lines(path: Path):
    return [] if not path.exists() else enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)


def _parse_line(path: Path, line_number: int, line: str, report: ImportReport) -> tuple[str, list[str]] | None:
    if not line.strip() or line.startswith("#"):
        return None
    if line.count(" - ") != 1:
        report.skipped_lines.append(f"{path}: line {line_number}: expected exactly one ' - ' separator")
        return None
    left, right = line.split(" - ")
    values = [value.strip() for value in right.split(" / ")]
    if not left.strip() or not right.strip() or any(not value for value in values):
        report.skipped_lines.append(f"{path}: line {line_number}: empty field")
        return None
    return left.strip(), values


def _parse_learning_sets(root: Path, vocabulary: OrderedDict[str, list[str]], report: ImportReport) -> list[LearningSet]:
    directory = root / "learning-sets"
    generated = root / "generated-reading-content"
    paths = sorted([
        *(directory.glob("*.md") if directory.exists() else []),
        *(path for source in (generated.iterdir() if generated.exists() else []) if source.is_dir() for path in (source / "learning-sets").glob("*.md")),
    ])
    report.learning_set_file_count = len(paths)
    learning_sets: list[LearningSet] = []
    known_ids: dict[str, tuple[Path, int]] = {}
    for path in paths:
        lines = list(_read_lines(path))
        key: str | None = None
        key_line: int | None = None
        title: str | None = None
        words: list[str] = []
        seen: set[str] = set()
        position = 0
        if not lines or lines[0][1].strip() != "---":
            report.fatal_errors.append(f"{path}: line 1: expected opening '---' for learning-set ID")
        else:
            position = 1
            closed = False
            while position < len(lines):
                number, raw_line = lines[position]
                line = raw_line.strip()
                position += 1
                if not line:
                    continue
                if line == "---":
                    closed = True
                    break
                if line.startswith("id: ") and line[4:].strip():
                    if key is not None:
                        report.fatal_errors.append(f"{path}: line {number}: duplicate learning-set ID")
                    else:
                        key = line[4:].strip()
                        key_line = number
                else:
                    report.fatal_errors.append(f"{path}: line {number}: expected 'id: lower-case-kebab-id'")
            if not closed:
                report.fatal_errors.append(f"{path}: missing closing '---' for learning-set ID")
            elif key is None:
                report.fatal_errors.append(f"{path}: missing learning-set ID")
            elif not LEARNING_SET_ID_PATTERN.fullmatch(key):
                report.fatal_errors.append(f"{path}: line {key_line}: learning-set ID '{key}' must use lower-case kebab-case")
            elif key in known_ids:
                previous_path, previous_line = known_ids[key]
                report.fatal_errors.append(
                    f"{path}: line {key_line}: learning-set ID '{key}' conflicts with {previous_path}: line {previous_line}"
                )
            else:
                known_ids[key] = (path, key_line)
        for number, raw_line in lines[position:]:
            line = raw_line.strip()
            if not line:
                continue
            if title is None:
                if not line.startswith("# ") or not line[2:].strip():
                    report.fatal_errors.append(f"{path}: line {number}: expected a '# Title' heading")
                    break
                title = line[2:].strip()
                continue
            if not line.startswith("- ") or not line[2:].strip():
                report.fatal_errors.append(f"{path}: line {number}: expected a '- dictionary word' entry")
                continue
            word = line[2:].strip()
            if word in seen:
                report.fatal_errors.append(f"{path}: line {number}: duplicate learning-set word '{word}'")
            elif word not in vocabulary:
                report.fatal_errors.append(f"{path}: line {number}: unknown dictionary word '{word}'")
            else:
                seen.add(word)
                words.append(word)
        if title is None:
            report.fatal_errors.append(f"{path}: expected a '# Title' heading")
        elif len(words) < MINIMUM_LEARNING_SET_WORDS:
            report.fatal_errors.append(
                f"{path}: learning set must contain at least {MINIMUM_LEARNING_SET_WORDS} dictionary words (found {len(words)})"
            )
        elif key is not None and LEARNING_SET_ID_PATTERN.fullmatch(key) and known_ids.get(key, (None, None))[0] == path:
            learning_sets.append(LearningSet(key, title, tuple(words)))
    return learning_sets


def _parse_learning_paths(root: Path, learning_sets: list[LearningSet], report: ImportReport) -> list[LearningPath]:
    directory = root / "learning-paths"
    generated = root / "generated-reading-content"
    paths = sorted([
        *(directory.glob("*.md") if directory.exists() else []),
        *(path for source in (generated.iterdir() if generated.exists() else []) if source.is_dir() for path in (source / "learning-paths").glob("*.md")),
    ])
    report.learning_path_file_count = len(paths)
    learning_paths: list[LearningPath] = []
    next_path_lines: dict[str, tuple[Path, int, str | None]] = {}
    known_ids: dict[str, tuple[Path, int]] = {}
    known_set_keys = {learning_set.key for learning_set in learning_sets}
    for path in paths:
        lines = list(_read_lines(path))
        key: str | None = None
        key_line: int | None = None
        grammar_thresholds = DEFAULT_GRAMMAR_THRESHOLDS
        grammar_thresholds_seen = False
        next_path_key: str | None = None
        next_path_line: int | None = None
        title: str | None = None
        learning_set_keys: list[str] = []
        seen: set[str] = set()
        position = 0
        if not lines or lines[0][1].strip() != "---":
            report.fatal_errors.append(f"{path}: line 1: expected opening '---' for learning-path ID")
        else:
            position = 1
            closed = False
            while position < len(lines):
                number, raw_line = lines[position]
                line = raw_line.strip()
                position += 1
                if not line:
                    continue
                if line == "---":
                    closed = True
                    break
                if line.startswith("id: ") and line[4:].strip():
                    if key is not None:
                        report.fatal_errors.append(f"{path}: line {number}: duplicate learning-path ID")
                    else:
                        key = line[4:].strip()
                        key_line = number
                elif line.startswith("grammar-thresholds: ") and line[20:].strip():
                    if grammar_thresholds_seen:
                        report.fatal_errors.append(f"{path}: line {number}: duplicate grammar-thresholds")
                    else:
                        grammar_thresholds_seen = True
                        try:
                            grammar_thresholds = tuple(int(value.strip()) for value in line[20:].split(","))
                            grammar_waves(grammar_thresholds)
                        except ValueError:
                            report.fatal_errors.append(
                                f"{path}: line {number}: grammar-thresholds must be one to five positive, strictly increasing integers"
                            )
                elif line.startswith("next-path: ") and line[11:].strip():
                    if next_path_line is not None:
                        report.fatal_errors.append(f"{path}: line {number}: duplicate next-path")
                    else:
                        next_path_key = line[11:].strip()
                        next_path_line = number
                        if not LEARNING_SET_ID_PATTERN.fullmatch(next_path_key):
                            report.fatal_errors.append(
                                f"{path}: line {number}: next-path '{next_path_key}' must use lower-case kebab-case"
                            )
                else:
                    report.fatal_errors.append(f"{path}: line {number}: expected learning-path metadata")
            if not closed:
                report.fatal_errors.append(f"{path}: missing closing '---' for learning-path ID")
            elif key is None:
                report.fatal_errors.append(f"{path}: missing learning-path ID")
            elif not LEARNING_SET_ID_PATTERN.fullmatch(key):
                report.fatal_errors.append(f"{path}: line {key_line}: learning-path ID '{key}' must use lower-case kebab-case")
            elif key in known_ids:
                previous_path, previous_line = known_ids[key]
                report.fatal_errors.append(
                    f"{path}: line {key_line}: learning-path ID '{key}' conflicts with {previous_path}: line {previous_line}"
                )
            else:
                known_ids[key] = (path, key_line)
        for number, raw_line in lines[position:]:
            line = raw_line.strip()
            if not line:
                continue
            if title is None:
                if not line.startswith("# ") or not line[2:].strip():
                    report.fatal_errors.append(f"{path}: line {number}: expected a '# Title' heading")
                    break
                title = line[2:].strip()
                continue
            if not line.startswith("- ") or not line[2:].strip():
                report.fatal_errors.append(f"{path}: line {number}: expected a '- learning-set-id' entry")
                continue
            learning_set_key = line[2:].strip()
            if learning_set_key in seen:
                report.fatal_errors.append(f"{path}: line {number}: duplicate learning-set ID '{learning_set_key}'")
            elif learning_set_key not in known_set_keys:
                report.fatal_errors.append(f"{path}: line {number}: unknown learning-set ID '{learning_set_key}'")
            else:
                seen.add(learning_set_key)
                learning_set_keys.append(learning_set_key)
        if title is None:
            report.fatal_errors.append(f"{path}: expected a '# Title' heading")
        elif not learning_set_keys:
            report.fatal_errors.append(f"{path}: learning path must contain at least one learning-set ID")
        elif key is not None and LEARNING_SET_ID_PATTERN.fullmatch(key) and known_ids.get(key, (None, None))[0] == path:
            learning_paths.append(LearningPath(key, title, tuple(learning_set_keys), grammar_thresholds, next_path_key))
            next_path_lines[key] = (path, next_path_line or 0, next_path_key)

    known_path_keys = {learning_path.key for learning_path in learning_paths}
    successors: dict[str, str] = {}
    for learning_path in learning_paths:
        key = learning_path.key
        source_path, line, successor = next_path_lines[key]
        if successor is None:
            continue
        if successor not in known_path_keys:
            report.fatal_errors.append(f"{source_path}: line {line}: unknown next-path ID '{successor}'")
        elif successor == key:
            report.fatal_errors.append(f"{source_path}: line {line}: next-path cannot reference itself")
        else:
            successors[key] = successor
    checked: set[str] = set()
    for start in successors:
        chain: list[str] = []
        current = start
        while current in successors and current not in checked and current not in chain:
            chain.append(current)
            current = successors[current]
        if current in chain:
            cycle = chain[chain.index(current):] + [current]
            source_path, line, _ = next_path_lines[current]
            report.fatal_errors.append(f"{source_path}: line {line}: next-path cycle detected ({' -> '.join(cycle)})")
        checked.update(chain)
    return learning_paths


def _parse_grammar_guides(root: Path, vocabulary: OrderedDict[str, list[str]], report: ImportReport) -> list[GrammarGuide]:
    directory = root / "grammar-guides"
    paths = sorted(directory.glob("*.md")) if directory.exists() else []
    report.grammar_guide_file_count = len(paths)
    guides: list[GrammarGuide] = []
    known_ids: dict[str, tuple[Path, int]] = {}
    for path in paths:
        lines = list(_read_lines(path))
        fields: dict[str, str] = {}
        examples: list[tuple[str, str]] = []
        position = 0
        if not lines or lines[0][1].strip() != "---":
            report.fatal_errors.append(f"{path}: line 1: expected opening '---' for grammar-guide metadata")
        else:
            position = 1
            closed = False
            while position < len(lines):
                number, raw_line = lines[position]
                line = raw_line.strip()
                position += 1
                if not line:
                    continue
                if line == "---":
                    closed = True
                    break
                if line.startswith("example: ") and line[9:].strip():
                    parts = [part.strip() for part in line[9:].split(" | ", 1)]
                    if len(parts) != 2 or not all(parts):
                        report.fatal_errors.append(f"{path}: line {number}: example must use 'Finnish | English'")
                    else:
                        examples.append((parts[0], parts[1]))
                elif line.startswith("verb: ") and line[6:].strip():
                    fields.setdefault("verbs", "")
                    fields["verbs"] = f"{fields['verbs']},{line[6:].strip()}".strip(",")
                elif ": " in line:
                    field, value = line.split(": ", 1)
                    if field not in {"id", "kind", "form", "triggers", "words", "sentence", "requires", "summary"} or not value.strip() or field in fields:
                        report.fatal_errors.append(f"{path}: line {number}: expected unique id, kind, form, triggers, words, sentence, requires, summary, or example metadata")
                    else:
                        fields[field] = value.strip()
                else:
                    report.fatal_errors.append(f"{path}: line {number}: expected grammar-guide metadata")
            if not closed:
                report.fatal_errors.append(f"{path}: missing closing '---' for grammar-guide metadata")
        body = lines[position:]
        title: str | None = None
        details: list[str] = []
        for number, raw_line in body:
            line = raw_line.rstrip()
            if title is None:
                if not line.strip():
                    continue
                if not line.startswith("# ") or not line[2:].strip():
                    report.fatal_errors.append(f"{path}: line {number}: expected a '# Title' heading")
                    break
                title = line[2:].strip()
            else:
                details.append(line)
        key = fields.get("id")
        kind = fields.get("kind", "form")
        target_form = fields.get("form")
        trigger_forms = tuple(part.strip() for part in fields.get("triggers", "").split(",") if part.strip())
        target_words = tuple(part.strip() for part in fields.get("words", "").split(",") if part.strip())
        government_lemmas = tuple(part.strip().casefold() for part in fields.get("verbs", "").split(",") if part.strip())
        sentence_trigger = fields.get("sentence")
        prerequisite_guide_keys = tuple(part.strip() for part in fields.get("requires", "").split(",") if part.strip())
        if key is None:
            report.fatal_errors.append(f"{path}: missing grammar-guide ID")
        elif not LEARNING_SET_ID_PATTERN.fullmatch(key):
            report.fatal_errors.append(f"{path}: grammar-guide ID '{key}' must use lower-case kebab-case")
        elif key in known_ids:
            previous_path, previous_line = known_ids[key]
            report.fatal_errors.append(f"{path}: grammar-guide ID '{key}' conflicts with {previous_path}: line {previous_line}")
        else:
            known_ids[key] = (path, 1)
        if kind not in {"form", "awareness"}:
            report.fatal_errors.append(f"{path}: grammar-guide kind must be 'form' or 'awareness'")
        if kind == "form" and target_form not in SUPPORTED_GRAMMAR_GUIDE_FORMS:
            report.fatal_errors.append(f"{path}: unsupported grammar-guide form '{target_form or ''}'")
        elif kind == "form" and trigger_forms:
            report.fatal_errors.append(f"{path}: form guides require one supported form and no triggers")
        if target_words and kind != "awareness":
            report.fatal_errors.append(f"{path}: word-targeted guides require awareness kind")
        if kind == "awareness" and (target_form is not None or (not trigger_forms and sentence_trigger is None)):
            report.fatal_errors.append(f"{path}: awareness guides require triggers or a sentence trigger, and no form")
        if government_lemmas and kind != "awareness":
            report.fatal_errors.append(f"{path}: verb-government entries require an awareness guide")
        if sentence_trigger is not None and (kind != "awareness" or sentence_trigger not in SENTENCE_GUIDE_TRIGGERS):
            report.fatal_errors.append(f"{path}: sentence guides require awareness kind and a supported sentence trigger")
        if len(set(government_lemmas)) != len(government_lemmas):
            report.fatal_errors.append(f"{path}: verb-government lemmas must be unique")
        invalid_triggers = [form for form in trigger_forms if form not in SUPPORTED_GRAMMAR_GUIDE_FORMS]
        if invalid_triggers:
            report.fatal_errors.append(f"{path}: unsupported grammar-guide trigger '{invalid_triggers[0]}'")
        if len(set(trigger_forms)) != len(trigger_forms):
            report.fatal_errors.append(f"{path}: grammar-guide triggers must be unique")
        if len(set(target_words)) != len(target_words):
            report.fatal_errors.append(f"{path}: grammar-guide words must be unique")
        for word in target_words:
            if word not in vocabulary:
                report.fatal_errors.append(f"{path}: grammar-guide word '{word}' is not in dictionary.txt")
        if len(set(prerequisite_guide_keys)) != len(prerequisite_guide_keys):
            report.fatal_errors.append(f"{path}: grammar-guide prerequisites must be unique")
        if "summary" not in fields:
            report.fatal_errors.append(f"{path}: missing grammar-guide summary")
        if len(examples) < 2:
            report.fatal_errors.append(f"{path}: grammar guide requires at least two examples")
        if title is None:
            report.fatal_errors.append(f"{path}: expected a '# Title' heading")
        effective_triggers = (target_form,) if kind == "form" and target_form in SUPPORTED_GRAMMAR_GUIDE_FORMS else trigger_forms
        if key and kind in {"form", "awareness"} and (effective_triggers or sentence_trigger in SENTENCE_GUIDE_TRIGGERS) and not invalid_triggers and title and "summary" in fields and len(examples) >= 2 and known_ids.get(key, (None,))[0] == path:
            guides.append(GrammarGuide(key, kind, effective_triggers, title, fields["summary"], tuple(examples), "\n".join(details).strip(), government_lemmas, target_words, sentence_trigger, prerequisite_guide_keys))
    guide_keys = {guide.key for guide in guides}
    for guide in guides:
        for prerequisite in guide.prerequisite_guide_keys:
            if prerequisite == guide.key:
                report.fatal_errors.append(f"grammar guide '{guide.key}' cannot require itself")
            elif prerequisite not in guide_keys:
                report.fatal_errors.append(f"grammar guide '{guide.key}' requires unknown guide '{prerequisite}'")
    return guides


def _parse_word_connections(
    root: Path, vocabulary: OrderedDict[str, list[str]], report: ImportReport,
) -> list[WordConnection]:
    """Read curated, low-pressure word relationship groups."""
    directory = root / "word-connections"
    paths = sorted(directory.glob("*.md")) if directory.exists() else []
    report.word_connection_file_count = len(paths)
    connections: list[WordConnection] = []
    known_ids: dict[str, tuple[Path, int]] = {}
    for path in paths:
        lines = list(_read_lines(path))
        fields: dict[str, str] = {}
        position = 0
        if not lines or lines[0][1].strip() != "---":
            report.fatal_errors.append(f"{path}: line 1: expected opening '---' for word-connection metadata")
        else:
            position = 1
            closed = False
            while position < len(lines):
                number, raw_line = lines[position]
                position += 1
                line = raw_line.strip()
                if not line:
                    continue
                if line == "---":
                    closed = True
                    break
                if ": " not in line:
                    report.fatal_errors.append(f"{path}: line {number}: expected word-connection metadata")
                    continue
                field, value = line.split(": ", 1)
                if field not in {"id", "type"} or not value.strip() or field in fields:
                    report.fatal_errors.append(f"{path}: line {number}: expected unique id or type metadata")
                else:
                    fields[field] = value.strip()
            if not closed:
                report.fatal_errors.append(f"{path}: missing closing '---' for word-connection metadata")
        title: str | None = None
        edges: list[tuple[str, str]] = []
        for number, raw_line in lines[position:]:
            line = raw_line.strip()
            if not line:
                continue
            if title is None:
                if line.startswith("# ") and line[2:].strip():
                    title = line[2:].strip()
                else:
                    report.fatal_errors.append(f"{path}: line {number}: expected a '# Title' heading")
                continue
            if not line.startswith("- ") or line.count(" -> ") != 1:
                report.fatal_errors.append(f"{path}: line {number}: expected '- source -> related word'")
                continue
            source, target = (part.strip() for part in line[2:].split(" -> ", 1))
            if not source or not target:
                report.fatal_errors.append(f"{path}: line {number}: word-connection words cannot be empty")
            elif source not in vocabulary or target not in vocabulary:
                missing = source if source not in vocabulary else target
                report.fatal_errors.append(f"{path}: line {number}: word-connection word '{missing}' is missing from dictionary.txt")
            elif (source, target) in edges:
                report.fatal_errors.append(f"{path}: line {number}: duplicate word-connection relationship '{source} -> {target}'")
            else:
                edges.append((source, target))
        key = fields.get("id")
        kind = fields.get("type", "network")
        if not key:
            report.fatal_errors.append(f"{path}: missing word-connection ID")
        elif not LEARNING_SET_ID_PATTERN.fullmatch(key):
            report.fatal_errors.append(f"{path}: word-connection ID '{key}' must use lower-case kebab-case")
        elif key in known_ids:
            previous_path, previous_line = known_ids[key]
            report.fatal_errors.append(f"{path}: word-connection ID '{key}' conflicts with {previous_path}: line {previous_line}")
        else:
            known_ids[key] = (path, 1)
        if kind not in {"network", "pattern"}:
            report.fatal_errors.append(f"{path}: word-connection type must be 'network' or 'pattern'")
        if title is None:
            report.fatal_errors.append(f"{path}: expected a '# Title' heading")
        if not edges:
            report.fatal_errors.append(f"{path}: word connection requires at least one relationship")
        if key and LEARNING_SET_ID_PATTERN.fullmatch(key) and known_ids.get(key, (None,))[0] == path and kind in {"network", "pattern"} and title and edges:
            connections.append(WordConnection(key, title, kind, tuple(edges)))
    return connections


def _parse_sentence_notes(
    root: Path, sentences: OrderedDict[str, list[str]], grammar_guides: list[GrammarGuide], report: ImportReport,
) -> list[SentenceNote]:
    """Read curated, exact-sentence grammar explanations."""
    directory = root / "sentence-notes"
    paths = sorted(directory.glob("*.md")) if directory.exists() else []
    report.sentence_note_file_count = len(paths)
    notes: list[SentenceNote] = []
    known_ids: dict[str, tuple[Path, int]] = {}
    guide_keys = {guide.key for guide in grammar_guides}
    for path in paths:
        lines = list(_read_lines(path))
        fields: dict[str, str] = {}
        position = 0
        if not lines or lines[0][1].strip() != "---":
            report.fatal_errors.append(f"{path}: line 1: expected opening '---' for sentence-note metadata")
        else:
            position = 1
            closed = False
            while position < len(lines):
                number, raw_line = lines[position]
                position += 1
                line = raw_line.strip()
                if not line:
                    continue
                if line == "---":
                    closed = True
                    break
                if ": " in line:
                    field, value = line.split(": ", 1)
                    if field not in {"id", "sentence", "guide", "summary"} or not value.strip() or field in fields:
                        report.fatal_errors.append(f"{path}: line {number}: expected unique id, sentence, guide, or summary metadata")
                    else:
                        fields[field] = value.strip()
                else:
                    report.fatal_errors.append(f"{path}: line {number}: expected sentence-note metadata")
            if not closed:
                report.fatal_errors.append(f"{path}: missing closing '---' for sentence-note metadata")
        body = lines[position:]
        title: str | None = None
        details: list[str] = []
        for number, raw_line in body:
            line = raw_line.rstrip()
            if title is None:
                if not line.strip():
                    continue
                if not line.startswith("# ") or not line[2:].strip():
                    report.fatal_errors.append(f"{path}: line {number}: expected a '# Title' heading")
                    break
                title = line[2:].strip()
            else:
                details.append(line)
        key = fields.get("id")
        if key is None:
            report.fatal_errors.append(f"{path}: missing sentence-note ID")
        elif not LEARNING_SET_ID_PATTERN.fullmatch(key):
            report.fatal_errors.append(f"{path}: sentence-note ID '{key}' must use lower-case kebab-case")
        elif key in known_ids:
            previous_path, previous_line = known_ids[key]
            report.fatal_errors.append(f"{path}: sentence-note ID '{key}' conflicts with {previous_path}: line {previous_line}")
        else:
            known_ids[key] = (path, 1)
        sentence = fields.get("sentence")
        if sentence is None:
            report.fatal_errors.append(f"{path}: missing source sentence")
        elif sentence not in sentences:
            report.fatal_errors.append(f"{path}: source sentence '{sentence}' was not found in imported sentences")
        guide_key = fields.get("guide")
        if guide_key is None:
            report.fatal_errors.append(f"{path}: missing parent grammar guide")
        elif guide_key not in guide_keys:
            report.fatal_errors.append(f"{path}: unknown parent grammar guide '{guide_key}'")
        if "summary" not in fields:
            report.fatal_errors.append(f"{path}: missing sentence-note summary")
        if title is None:
            report.fatal_errors.append(f"{path}: expected a '# Title' heading")
        if key and sentence in sentences and guide_key in guide_keys and title and "summary" in fields and known_ids.get(key, (None,))[0] == path:
            notes.append(SentenceNote(key, sentence, guide_key, title, fields["summary"], "\n".join(details).strip()))
    return notes


def _parse_learning_landmarks(root: Path, learning_sets: list[LearningSet], learning_paths: list[LearningPath], report: ImportReport) -> list[LearningLandmark]:
    paths = sorted((root / "learning-landmarks").glob("*.md")) if (root / "learning-landmarks").exists() else []
    report.learning_landmark_file_count = len(paths)
    landmarks: list[LearningLandmark] = []
    keys: set[str] = set()
    targets: set[tuple[str, str]] = set()
    valid = {"path": {item.key for item in learning_paths}, "set": {item.key for item in learning_sets}}
    for path in paths:
        lines = list(_read_lines(path)); fields: dict[str, str] = {}; examples: list[tuple[str, str]] = []; position = 0
        if not lines or lines[0][1].strip() != "---": report.fatal_errors.append(f"{path}: line 1: expected opening '---' for learning-landmark metadata")
        else:
            position = 1; closed = False
            while position < len(lines):
                number, raw = lines[position]; position += 1; line = raw.strip()
                if not line: continue
                if line == "---": closed = True; break
                if line.startswith("example: "):
                    parts = [part.strip() for part in line[9:].split(" | ", 1)]
                    if len(parts) == 2 and all(parts): examples.append((parts[0], parts[1]))
                    else: report.fatal_errors.append(f"{path}: line {number}: example must use 'Finnish | English'")
                elif ": " in line:
                    field, value = line.split(": ", 1)
                    if field not in {"id", "target", "summary"} or not value.strip() or field in fields: report.fatal_errors.append(f"{path}: line {number}: expected unique id, target, summary, or example metadata")
                    else: fields[field] = value.strip()
                else: report.fatal_errors.append(f"{path}: line {number}: expected learning-landmark metadata")
            if not closed: report.fatal_errors.append(f"{path}: missing closing '---' for learning-landmark metadata")
        body = lines[position:]; title = None; details: list[str] = []
        for number, raw in body:
            if title is None:
                if not raw.strip(): continue
                if raw.startswith("# ") and raw[2:].strip(): title = raw[2:].strip()
                else: report.fatal_errors.append(f"{path}: line {number}: expected a '# Title' heading")
            else: details.append(raw.rstrip())
        key = fields.get("id"); target = fields.get("target", ""); target_type, _, target_key = target.partition(":")
        if not key or not LEARNING_SET_ID_PATTERN.fullmatch(key): report.fatal_errors.append(f"{path}: learning-landmark ID must use lower-case kebab-case")
        elif key in keys: report.fatal_errors.append(f"{path}: duplicate learning-landmark ID '{key}'")
        else: keys.add(key)
        if target_type not in valid or target_key not in valid.get(target_type, set()): report.fatal_errors.append(f"{path}: unknown landmark target '{target}'")
        elif (target_type, target_key) in targets: report.fatal_errors.append(f"{path}: duplicate landmark target '{target}'")
        else: targets.add((target_type, target_key))
        if "summary" not in fields: report.fatal_errors.append(f"{path}: missing learning-landmark summary")
        if len(examples) < 2: report.fatal_errors.append(f"{path}: learning landmark requires at least two examples")
        if key and target_type in valid and target_key in valid.get(target_type, set()) and title and "summary" in fields and len(examples) >= 2:
            landmarks.append(LearningLandmark(key, target_type, target_key, title, fields["summary"], tuple(examples), "\n".join(details).strip()))
    return landmarks


def _parse_reading_texts(root: Path, report: ImportReport) -> list[ReadingText]:
    """Read generated, learning-path-linked Finnish reading texts only."""
    generated = root / "generated-reading-content"
    paths = sorted(source / "reading-text.md" for source in (generated.iterdir() if generated.exists() else []) if source.is_dir() and (source / "reading-text.md").exists())
    report.reading_text_file_count = len(paths)
    reading_texts: list[ReadingText] = []
    known_ids: dict[str, tuple[Path, int]] = {}
    for path in paths:
        lines = list(_read_lines(path))
        key: str | None = None
        key_line: int | None = None
        learning_path_key: str | None = None
        difficulty: int | None = None
        source_name: str | None = None
        position = 0
        if not lines or lines[0][1].strip() != "---":
            report.fatal_errors.append(f"{path}: line 1: expected opening '---' for reading-text ID")
        else:
            position = 1
            closed = False
            while position < len(lines):
                number, raw_line = lines[position]
                position += 1
                line = raw_line.strip()
                if not line:
                    continue
                if line == "---":
                    closed = True
                    break
                if line.startswith("id: ") and line[4:].strip() and key is None:
                    key = line[4:].strip()
                    key_line = number
                elif line.startswith("learning-path: ") and line[15:].strip() and learning_path_key is None:
                    learning_path_key = line[15:].strip()
                elif line.startswith("difficulty: ") and line[12:].strip() and difficulty is None and line[12:].strip() in {"1", "2", "3"}:
                    difficulty = int(line[12:].strip())
                elif line.startswith("source: ") and line[8:].strip() and source_name is None:
                    source_name = line[8:].strip()
                else:
                    report.fatal_errors.append(f"{path}: line {number}: expected reading-text metadata")
            if not closed:
                report.fatal_errors.append(f"{path}: missing closing '---' for reading-text ID")
        title: str | None = None
        paragraphs: list[tuple[str | None, str]] = []
        current_paragraph: list[str] = []
        current_heading: str | None = None

        def finish_paragraph() -> None:
            nonlocal current_paragraph
            if current_paragraph:
                paragraphs.append((current_heading, " ".join(current_paragraph)))
                current_paragraph = []

        for number, raw_line in lines[position:]:
            line = raw_line.strip()
            if title is None:
                if not line:
                    continue
                if line.startswith("# ") and line[2:].strip():
                    title = line[2:].strip()
                else:
                    report.fatal_errors.append(f"{path}: line {number}: expected a '# Title' heading")
                    break
                continue
            if not line:
                finish_paragraph()
                continue
            if line.startswith("## ") and line[3:].strip():
                finish_paragraph()
                current_heading = line[3:].strip()
                continue
            if line.startswith("#"):
                report.fatal_errors.append(f"{path}: line {number}: reading texts support only '## Subheading' after the title")
                continue
            current_paragraph.append(line)
        finish_paragraph()
        if key is None:
            report.fatal_errors.append(f"{path}: missing reading-text ID")
        elif not LEARNING_SET_ID_PATTERN.fullmatch(key):
            report.fatal_errors.append(f"{path}: line {key_line}: reading-text ID '{key}' must use lower-case kebab-case")
        elif key in known_ids:
            previous_path, previous_line = known_ids[key]
            report.fatal_errors.append(f"{path}: line {key_line}: reading-text ID '{key}' conflicts with {previous_path}: line {previous_line}")
        else:
            known_ids[key] = (path, key_line or 1)
        if title is None:
            report.fatal_errors.append(f"{path}: expected a '# Title' heading")
        if not paragraphs:
            report.fatal_errors.append(f"{path}: reading text requires at least one Finnish paragraph")
        token_set = frozenset(tokens(" ".join(paragraph for _, paragraph in paragraphs)))
        if paragraphs and not token_set:
            report.fatal_errors.append(f"{path}: reading text must contain Finnish word tokens")
        if key and LEARNING_SET_ID_PATTERN.fullmatch(key) and known_ids.get(key, (None,))[0] == path and title and paragraphs and token_set:
            reading_texts.append(ReadingText(key, title, tuple(paragraphs), token_set, learning_path_key, difficulty, source_name))
    return reading_texts


def _learning_set_coverage(
    learning_sets: list[LearningSet], forms: OrderedDict[str, list[GeneratedForm]], sentence_support: SentenceSupportIndex,
) -> list[LearningSetCoverage]:
    def support(surface: str) -> int:
        if _single_token(surface) is None:
            return 0
        return len(sentence_support.supporting_sentences(surface))

    return [
        LearningSetCoverage(
            learning_set.title,
            len(learning_set.words),
            sum(len(forms[word]) for word in learning_set.words),
            sum(support(word) == 0 for word in learning_set.words),
            sum(support(form.form) < 2 for word in learning_set.words for form in forms[word]),
        )
        for learning_set in learning_sets
    ]


def _recommendation_surfaces(vocabulary: OrderedDict[str, list[str]], forms: OrderedDict[str, list[GeneratedForm]], sentence_support: SentenceSupportIndex, frequency_words: OrderedDict[str, int]) -> set[str]:
    known: set[str] = set()
    for word in vocabulary:
        word_tokens = tokens(word)
        if len(word_tokens) == 1 and next(iter(word_tokens)) == word.casefold():
            known.update(word_tokens)
    for form_cards in forms.values():
        for form_card in form_cards:
            form_tokens = tokens(form_card.form)
            if len(form_tokens) == 1 and next(iter(form_tokens)) == form_card.form.casefold():
                known.update(form_tokens)
    related_sentences = set().union(*(sentence_support.sentences_by_token.get(token, frozenset()) for token in known)) if known else set()
    candidates = {
        token
        for sentence in related_sentences
        for token in sentence_support.tokens_by_sentence[sentence]
        if len(token) >= 3 and token not in known and token in frequency_words
    }
    ranks = {token: rank for rank, token in enumerate(frequency_words, start=1)}
    return set(sorted(candidates, key=ranks.__getitem__)[:RECOMMENDATION_LEMMA_CANDIDATE_LIMIT])


def parse_content(project_root: Path, *, progress: ProgressReporter | None = None) -> ImportedContent:
    report = ImportReport()
    vocabulary: OrderedDict[str, list[str]] = OrderedDict()
    sentences: OrderedDict[str, list[str]] = OrderedDict()
    frequency_words: OrderedDict[str, int] = OrderedDict()
    dictionary_path = project_root / "dictionary.txt"
    report.dictionary_file_count = int(dictionary_path.exists())
    if progress:
        progress("Reading dictionary")
    for number, line in _read_lines(dictionary_path):
        parsed = _parse_line(dictionary_path, number, line, report)
        if parsed is None:
            continue
        finnish, meanings = parsed
        if finnish in vocabulary:
            report.duplicate_vocabulary_count += 1
            report.skipped_lines.append(f"{dictionary_path}: line {number}: duplicate vocabulary '{finnish}'")
            continue
        vocabulary[finnish] = list(OrderedDict.fromkeys(meanings))
    if progress:
        progress(f"Dictionary: {len(vocabulary):,} entries")

    if progress:
        progress("Reading learning sets")
    learning_sets = _parse_learning_sets(project_root, vocabulary, report)
    if progress:
        progress("Reading learning paths")
    learning_paths = _parse_learning_paths(project_root, learning_sets, report)
    if progress:
        progress("Reading grammar guides")
    grammar_guides = _parse_grammar_guides(project_root, vocabulary, report)
    learning_landmarks = _parse_learning_landmarks(project_root, learning_sets, learning_paths, report)
    if progress:
        progress("Reading word connections")
    word_connections = _parse_word_connections(project_root, vocabulary, report)
    if progress:
        progress("Reading generated reading texts")
    reading_texts = _parse_reading_texts(project_root, report)
    known_path_keys = {path.key for path in learning_paths}
    for reading_text in reading_texts:
        if reading_text.learning_path_key is None or reading_text.difficulty is None:
            report.fatal_errors.append(f"reading text '{reading_text.key}' requires learning-path and difficulty metadata")
        elif reading_text.learning_path_key not in known_path_keys:
            report.fatal_errors.append(f"reading text '{reading_text.key}' references unknown learning path '{reading_text.learning_path_key}'")

    sentences_dir = project_root / "sentences"
    sentence_paths = (
        sorted(
            (path for pattern in ("*.txt", "*/*.txt") for path in sentences_dir.glob(pattern) if path.is_file()),
            key=lambda path: path.relative_to(sentences_dir).as_posix(),
        )
        if sentences_dir.exists() else []
    )
    report.sentence_file_count = len(sentence_paths)
    for file_number, sentence_path in enumerate(sentence_paths, start=1):
        relative_path = sentence_path.relative_to(sentences_dir).as_posix()
        if progress:
            progress(f"Reading sentences ({file_number}/{len(sentence_paths)}): {relative_path}")
        for number, line in _read_lines(sentence_path):
            if progress and number % 10_000 == 0:
                progress(f"Reading sentences ({file_number}/{len(sentence_paths)}): {relative_path} — {number:,} lines")
            parsed = _parse_line(Path("sentences") / relative_path, number, line, report)
            if parsed is None:
                continue
            finnish, translations = parsed
            if finnish in sentences:
                report.duplicate_sentence_count += 1
            else:
                sentences[finnish] = []
            for translation in translations:
                if translation in sentences[finnish]:
                    report.duplicate_translation_count += 1
                else:
                    sentences[finnish].append(translation)
    if progress:
        progress(f"Sentences: {len(sentences):,} unique")
    sentence_notes = _parse_sentence_notes(project_root, sentences, grammar_guides, report)

    forms_only_words = {
        word for word, meanings in vocabulary.items()
        if word[:1].isupper() and all(meaning == word for meaning in meanings)
    }

    source_path = project_root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl"
    index_path = project_root / "data" / "kaikki-forms.sqlite"
    locator_path = project_root / "data" / "kaikki-locations.sqlite"
    if not source_path.exists() and not index_path.exists():
        report.fatal_errors.append(f"missing Kaikki source and index: {source_path}")

    frequency_path = project_root / "frequency" / "fi_50k.txt"
    report.frequency_file_count = int(frequency_path.exists())
    if progress:
        progress("Reading frequency list")
    if not frequency_path.exists():
        report.fatal_errors.append(f"missing required frequency file: {frequency_path}")
    else:
        for number, line in _read_lines(frequency_path):
            fields = line.split()
            if len(fields) != 2:
                report.fatal_errors.append(f"{frequency_path}: line {number}: expected word and positive frequency count")
                continue
            word, count_text = fields
            try:
                count = int(count_text)
            except ValueError:
                report.fatal_errors.append(f"{frequency_path}: line {number}: invalid frequency count '{count_text}'")
                continue
            if count <= 0:
                report.fatal_errors.append(f"{frequency_path}: line {number}: frequency count must be positive")
                continue
            token = word.casefold()
            if token in frequency_words:
                report.fatal_errors.append(f"{frequency_path}: line {number}: duplicate frequency word '{word}'")
                continue
            frequency_words[token] = count
    if progress:
        progress(f"Frequency list: {len(frequency_words):,} entries")

    report.vocabulary_count = len(vocabulary)
    report.frequency_entry_count = len(frequency_words)
    if report.fatal_errors:
        return ImportedContent(
            vocabulary, forms_only_words, OrderedDict((word, []) for word in vocabulary), sentences, SentenceSupportIndex(sentences),
            reading_texts, frequency_words, {}, learning_sets, learning_paths, grammar_guides, sentence_notes, {}, {}, {}, {}, {}, learning_landmarks, word_connections, report,
        )

    government_lemmas = {lemma for guide in grammar_guides for lemma in guide.government_lemmas}
    imperative_lemmas = set(vocabulary) if any(guide.sentence_trigger == "imperative" for guide in grammar_guides) else set()
    if source_path.exists():
        index_path.parent.mkdir(parents=True, exist_ok=True)
        index_update = ensure_index(
            source_path, index_path, set(vocabulary).union(government_lemmas),
            imperative_lemmas=imperative_lemmas, progress=progress, locator_path=locator_path,
        )
        report.kaikki_index_rebuilt = index_update.form_index_updated
        report.kaikki_locator_rebuilt = index_update.locator_rebuilt

    government_surfaces: dict[str, set[str]] = {}
    if government_lemmas and source_path.exists():
        if progress:
            progress("Loading verb-government forms")
        government_surfaces = government_verb_surfaces(index_path, government_lemmas)
    imperative_surfaces = imperative_verb_surfaces(index_path, imperative_lemmas)
    possessive_surfaces = possessive_form_surfaces(index_path, set(vocabulary)) if any(guide.sentence_trigger == "possessive" for guide in grammar_guides) else {}
    negative_surfaces = negative_context_surfaces(index_path, set(vocabulary)) if any(
        guide.sentence_trigger in {"negative-conditional", "negative-passive", "negative-imperative"}
        for guide in grammar_guides
    ) else {}

    forms: OrderedDict[str, list[GeneratedForm]] = OrderedDict()
    if index_path.exists():
        if progress:
            progress("Loading generated grammar forms")
        for word in vocabulary:
            generated, alternatives = generated_forms(index_path, word)
            forms[word] = generated
            if not generated:
                report.missing_lexicon_profiles.append(word)
            if alternatives:
                report.form_alternatives[word] = alternatives
    else:
        forms = OrderedDict((word, []) for word in vocabulary)

    if progress:
        progress("Reading puhekieli mappings")
    spoken_mappings = _parse_spoken_mappings(project_root, report)
    known_surfaces = {
        token
        for surface in [*vocabulary, *(form.form for entries in forms.values() for form in entries)]
        if (token := _single_token(surface)) is not None
    }
    mapping_path = project_root / "puhekieli" / "mappings.md"
    for spoken, standard in spoken_mappings.items():
        if standard not in known_surfaces:
            report.fatal_errors.append(f"{mapping_path}: kirjakieli surface '{standard}' is not a known vocabulary or form surface")

    sentence_support = SentenceSupportIndex(sentences)

    recommendation_index_path = project_root / "data" / "kaikki-recommendations.sqlite"
    recommendation_surfaces = _recommendation_surfaces(vocabulary, forms, sentence_support, frequency_words)
    lemma_mappings: dict[str, str] = {}
    if source_path.exists():
        report.recommendation_lemma_index_rebuilt = ensure_recommendation_index(source_path, recommendation_index_path, recommendation_surfaces, progress=progress)
    lemma_mappings = recommendation_lemmas(recommendation_index_path)

    report.vocabulary_count = len(vocabulary)
    report.form_count = sum(len(entries) for entries in forms.values())
    report.sentence_count = len(sentences)
    report.reading_text_count = len(reading_texts)
    report.translation_count = sum(len(translations) for translations in sentences.values())
    report.frequency_entry_count = len(frequency_words)
    report.learning_set_coverage = _learning_set_coverage(learning_sets, forms, sentence_support)
    words_by_learning_set = {learning_set.key: learning_set.words for learning_set in learning_sets}
    report.learning_path_readiness = analyze_learning_path_readiness(
        [
            (path.key, path.title, tuple(dict.fromkeys(
                word for set_key in path.learning_set_keys for word in words_by_learning_set[set_key]
            )), path.grammar_thresholds)
            for path in learning_paths
        ],
        ((base_word, form.card_key, form.form, form.prompt_label) for base_word, entries in forms.items() for form in entries),
        sentences, sentence_support,
    )
    if progress:
        progress("Analyzing content health")
    report.content_health = analyze_content_health(
        vocabulary,
        ((base_word, form.form, form.prompt_label) for base_word, entries in forms.items() for form in entries),
        sentences,
        recognized_surfaces=tuple(
            surface
            for surface_sets in (imperative_surfaces, possessive_surfaces, negative_surfaces)
            for surfaces in surface_sets.values()
            for surface in surfaces
        ) + tuple(spoken_mappings),
        recognize_question_particles=any(guide.key == "question-particle" for guide in grammar_guides),
        frequency_ranks={token: rank for rank, token in enumerate(frequency_words, start=1)},
        sentence_support=sentence_support,
    )
    return ImportedContent(vocabulary, forms_only_words, forms, sentences, sentence_support, reading_texts, frequency_words, lemma_mappings, learning_sets, learning_paths, grammar_guides, sentence_notes, government_surfaces, imperative_surfaces, possessive_surfaces, negative_surfaces, spoken_mappings, learning_landmarks, word_connections, report)


SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE vocabulary (id INTEGER PRIMARY KEY, finnish TEXT NOT NULL UNIQUE, meaning_quizzable INTEGER NOT NULL CHECK (meaning_quizzable IN (0, 1)));
CREATE TABLE vocabulary_meanings (vocabulary_id INTEGER NOT NULL REFERENCES vocabulary(id) ON DELETE CASCADE, meaning TEXT NOT NULL, ordinal INTEGER NOT NULL, PRIMARY KEY (vocabulary_id, meaning));
CREATE INDEX idx_vocabulary_meanings_vocab ON vocabulary_meanings(vocabulary_id);
CREATE TABLE word_forms (id INTEGER PRIMARY KEY, vocabulary_id INTEGER NOT NULL REFERENCES vocabulary(id) ON DELETE CASCADE, card_key TEXT NOT NULL, form TEXT NOT NULL, profile TEXT NOT NULL, prompt_label TEXT NOT NULL, UNIQUE (vocabulary_id, card_key));
CREATE INDEX idx_word_forms_vocab ON word_forms(vocabulary_id);
CREATE TABLE learning_sets (key TEXT PRIMARY KEY, title TEXT NOT NULL);
CREATE TABLE learning_set_words (set_key TEXT NOT NULL REFERENCES learning_sets(key) ON DELETE CASCADE, vocabulary_id INTEGER NOT NULL REFERENCES vocabulary(id) ON DELETE CASCADE, PRIMARY KEY (set_key, vocabulary_id));
CREATE INDEX idx_learning_set_words_vocab ON learning_set_words(vocabulary_id);
CREATE TABLE learning_paths (key TEXT PRIMARY KEY, title TEXT NOT NULL, grammar_thresholds_json TEXT NOT NULL, next_path_key TEXT REFERENCES learning_paths(key));
CREATE TABLE learning_path_sets (path_key TEXT NOT NULL REFERENCES learning_paths(key) ON DELETE CASCADE, set_key TEXT NOT NULL REFERENCES learning_sets(key) ON DELETE CASCADE, ordinal INTEGER NOT NULL, PRIMARY KEY (path_key, set_key), UNIQUE (path_key, ordinal));
CREATE INDEX idx_learning_path_sets_set ON learning_path_sets(set_key);
CREATE TABLE grammar_guides (key TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK (kind IN ('form', 'awareness')), sentence_trigger TEXT, title TEXT NOT NULL, summary TEXT NOT NULL, examples_json TEXT NOT NULL, details_markdown TEXT NOT NULL);
CREATE TABLE grammar_guide_triggers (guide_key TEXT NOT NULL REFERENCES grammar_guides(key) ON DELETE CASCADE, target_form TEXT NOT NULL, ordinal INTEGER NOT NULL, PRIMARY KEY (guide_key, target_form), UNIQUE (guide_key, ordinal));
CREATE INDEX idx_grammar_guide_triggers_target_form ON grammar_guide_triggers(target_form, guide_key);
CREATE TABLE grammar_guide_words (guide_key TEXT NOT NULL REFERENCES grammar_guides(key) ON DELETE CASCADE, vocabulary_id INTEGER NOT NULL REFERENCES vocabulary(id) ON DELETE CASCADE, PRIMARY KEY (guide_key, vocabulary_id));
CREATE INDEX idx_grammar_guide_words_vocabulary ON grammar_guide_words(vocabulary_id, guide_key);
CREATE TABLE grammar_guide_government_surfaces (guide_key TEXT NOT NULL REFERENCES grammar_guides(key) ON DELETE CASCADE, surface TEXT NOT NULL, PRIMARY KEY (guide_key, surface));
CREATE INDEX idx_grammar_guide_government_surfaces_surface ON grammar_guide_government_surfaces(surface, guide_key);
CREATE TABLE grammar_guide_imperative_surfaces (guide_key TEXT NOT NULL REFERENCES grammar_guides(key) ON DELETE CASCADE, surface TEXT NOT NULL, PRIMARY KEY (guide_key, surface));
CREATE TABLE grammar_guide_possessive_surfaces (guide_key TEXT NOT NULL REFERENCES grammar_guides(key) ON DELETE CASCADE, surface TEXT NOT NULL, PRIMARY KEY (guide_key, surface));
CREATE TABLE grammar_guide_sentence_surfaces (guide_key TEXT NOT NULL REFERENCES grammar_guides(key) ON DELETE CASCADE, surface TEXT NOT NULL, PRIMARY KEY (guide_key, surface));
CREATE INDEX idx_grammar_guide_sentence_surfaces_surface ON grammar_guide_sentence_surfaces(surface, guide_key);
CREATE TABLE grammar_guide_prerequisites (guide_key TEXT NOT NULL REFERENCES grammar_guides(key) ON DELETE CASCADE, prerequisite_guide_key TEXT NOT NULL REFERENCES grammar_guides(key), PRIMARY KEY (guide_key, prerequisite_guide_key), CHECK (guide_key <> prerequisite_guide_key));
CREATE TABLE grammar_guide_spoken_surfaces (guide_key TEXT NOT NULL REFERENCES grammar_guides(key) ON DELETE CASCADE, surface TEXT NOT NULL, standard_surface TEXT NOT NULL, PRIMARY KEY (guide_key, surface));
CREATE INDEX idx_grammar_guide_spoken_surfaces_surface ON grammar_guide_spoken_surfaces(surface, guide_key);
CREATE TABLE learning_landmarks (key TEXT PRIMARY KEY, target_type TEXT NOT NULL CHECK (target_type IN ('path', 'set')), target_key TEXT NOT NULL, title TEXT NOT NULL, summary TEXT NOT NULL, examples_json TEXT NOT NULL, details_markdown TEXT NOT NULL, UNIQUE(target_type, target_key));
CREATE TABLE word_connection_groups (key TEXT PRIMARY KEY, title TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('network', 'pattern')));
CREATE TABLE word_connection_edges (group_key TEXT NOT NULL REFERENCES word_connection_groups(key) ON DELETE CASCADE, source_vocabulary_id INTEGER NOT NULL REFERENCES vocabulary(id) ON DELETE CASCADE, target_vocabulary_id INTEGER NOT NULL REFERENCES vocabulary(id) ON DELETE CASCADE, ordinal INTEGER NOT NULL, PRIMARY KEY (group_key, ordinal), UNIQUE(group_key, source_vocabulary_id, target_vocabulary_id));
CREATE INDEX idx_word_connection_edges_source ON word_connection_edges(source_vocabulary_id, group_key);
CREATE TABLE sentences (id INTEGER PRIMARY KEY, finnish TEXT NOT NULL UNIQUE);
CREATE TABLE sentence_translations (sentence_id INTEGER NOT NULL REFERENCES sentences(id) ON DELETE CASCADE, english TEXT NOT NULL, ordinal INTEGER NOT NULL, PRIMARY KEY (sentence_id, english));
CREATE INDEX idx_sentence_translations_sentence ON sentence_translations(sentence_id);
CREATE TABLE sentence_notes (key TEXT PRIMARY KEY, sentence_id INTEGER NOT NULL REFERENCES sentences(id) ON DELETE CASCADE, guide_key TEXT NOT NULL REFERENCES grammar_guides(key) ON DELETE CASCADE, title TEXT NOT NULL, summary TEXT NOT NULL, details_markdown TEXT NOT NULL, UNIQUE (sentence_id, key));
CREATE INDEX idx_sentence_notes_sentence ON sentence_notes(sentence_id, guide_key);
CREATE TABLE sentence_tokens (token_casefold TEXT NOT NULL, sentence_id INTEGER NOT NULL REFERENCES sentences(id) ON DELETE CASCADE, PRIMARY KEY (token_casefold, sentence_id));
CREATE TABLE reading_texts (key TEXT PRIMARY KEY, title TEXT NOT NULL, learning_path_key TEXT NOT NULL REFERENCES learning_paths(key) ON DELETE CASCADE, difficulty INTEGER NOT NULL CHECK (difficulty BETWEEN 1 AND 3), source TEXT);
CREATE TABLE reading_text_paragraphs (reading_text_key TEXT NOT NULL REFERENCES reading_texts(key) ON DELETE CASCADE, ordinal INTEGER NOT NULL, heading TEXT, finnish TEXT NOT NULL, PRIMARY KEY (reading_text_key, ordinal));
CREATE TABLE reading_text_tokens (reading_text_key TEXT NOT NULL REFERENCES reading_texts(key) ON DELETE CASCADE, token_casefold TEXT NOT NULL, PRIMARY KEY (reading_text_key, token_casefold));
CREATE INDEX idx_reading_text_tokens_token ON reading_text_tokens(token_casefold, reading_text_key);
CREATE TABLE frequency_words (token_casefold TEXT PRIMARY KEY, frequency_rank INTEGER NOT NULL UNIQUE, frequency_count INTEGER NOT NULL CHECK (frequency_count > 0));
CREATE TABLE recommendation_lemmas (surface TEXT PRIMARY KEY, lemma TEXT NOT NULL);
CREATE TABLE content_metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE content_health_findings (category TEXT NOT NULL, ordinal INTEGER NOT NULL, word TEXT, base_word TEXT, form TEXT, prompt_label TEXT, sentence_count INTEGER, finnish TEXT, english_translations_json TEXT, PRIMARY KEY (category, ordinal));
CREATE INDEX idx_content_health_findings_category ON content_health_findings(category, ordinal);
CREATE TABLE learning_path_readiness (path_key TEXT PRIMARY KEY REFERENCES learning_paths(key) ON DELETE CASCADE, reachable_families_json TEXT NOT NULL, missing_profiles_json TEXT NOT NULL, base_without_sentences_json TEXT NOT NULL, blocked_families_json TEXT NOT NULL, warning_count INTEGER NOT NULL);
CREATE TABLE learning_path_readiness_forms (path_key TEXT NOT NULL REFERENCES learning_paths(key) ON DELETE CASCADE, ordinal INTEGER NOT NULL, base_word TEXT NOT NULL, form TEXT NOT NULL, prompt_label TEXT NOT NULL, sentence_count INTEGER NOT NULL, PRIMARY KEY (path_key, ordinal));
CREATE INDEX idx_learning_path_readiness_forms_path ON learning_path_readiness_forms(path_key, ordinal);
"""


def _build_database(path: Path, content: ImportedContent, revision: str) -> None:
    with open_connection(path) as connection:
        connection.executescript(SCHEMA)
        with connection:
            for word, meanings in content.vocabulary.items():
                vocabulary_id = connection.execute(
                    "INSERT INTO vocabulary (finnish, meaning_quizzable) VALUES (?, ?)",
                    (word, int(word not in content.forms_only_words)),
                ).lastrowid
                connection.executemany("INSERT INTO vocabulary_meanings (vocabulary_id, meaning, ordinal) VALUES (?, ?, ?)", [(vocabulary_id, meaning, ordinal) for ordinal, meaning in enumerate(meanings)])
                connection.executemany("INSERT INTO word_forms (vocabulary_id, card_key, form, profile, prompt_label) VALUES (?, ?, ?, ?, ?)", [(vocabulary_id, form.card_key, form.form, form.profile, form.prompt_label) for form in content.forms[word]])
            vocabulary_ids = {word: vocabulary_id for word, vocabulary_id in connection.execute("SELECT finnish, id FROM vocabulary")}
            connection.executemany("INSERT INTO learning_sets (key, title) VALUES (?, ?)", [(learning_set.key, learning_set.title) for learning_set in content.learning_sets])
            connection.executemany(
                "INSERT INTO learning_set_words (set_key, vocabulary_id) VALUES (?, ?)",
                [(learning_set.key, vocabulary_ids[word]) for learning_set in content.learning_sets for word in learning_set.words],
            )
            connection.executemany("INSERT INTO learning_landmarks (key, target_type, target_key, title, summary, examples_json, details_markdown) VALUES (?, ?, ?, ?, ?, ?, ?)", [(item.key, item.target_type, item.target_key, item.title, item.summary, json.dumps(item.examples, ensure_ascii=False), item.details_markdown) for item in content.learning_landmarks])
            connection.executemany(
                "INSERT INTO word_connection_groups (key, title, kind) VALUES (?, ?, ?)",
                [(connection_group.key, connection_group.title, connection_group.kind) for connection_group in content.word_connections],
            )
            connection.executemany(
                "INSERT INTO word_connection_edges (group_key, source_vocabulary_id, target_vocabulary_id, ordinal) VALUES (?, ?, ?, ?)",
                [
                    (connection_group.key, vocabulary_ids[source], vocabulary_ids[target], ordinal)
                    for connection_group in content.word_connections
                    for ordinal, (source, target) in enumerate(connection_group.edges)
                ],
            )
            connection.executemany(
                "INSERT INTO learning_paths (key, title, grammar_thresholds_json) VALUES (?, ?, ?)",
                [(learning_path.key, learning_path.title, json.dumps(learning_path.grammar_thresholds)) for learning_path in content.learning_paths],
            )
            connection.executemany(
                "UPDATE learning_paths SET next_path_key = ? WHERE key = ?",
                [(learning_path.next_path_key, learning_path.key) for learning_path in content.learning_paths if learning_path.next_path_key is not None],
            )
            connection.executemany(
                "INSERT INTO learning_path_sets (path_key, set_key, ordinal) VALUES (?, ?, ?)",
                [
                    (learning_path.key, set_key, ordinal)
                    for learning_path in content.learning_paths
                    for ordinal, set_key in enumerate(learning_path.learning_set_keys)
                ],
            )
            if content.report.content_health:
                health = content.report.content_health
                rows = []
                for category, findings in (
                    ("missing_profiles", health.missing_profiles),
                    ("base_without_sentences", health.base_without_sentences),
                    ("under_supported_forms", health.under_supported_forms),
                    ("untracked_sentences", health.untracked_sentences),
                ):
                    for ordinal, finding in enumerate(findings):
                        rows.append((category, ordinal, getattr(finding, "word", None), getattr(finding, "base_word", None), getattr(finding, "form", None), getattr(finding, "prompt_label", None), getattr(finding, "sentence_count", None), getattr(finding, "finnish", None), json.dumps(getattr(finding, "english_translations", None), ensure_ascii=False)))
                connection.executemany("INSERT INTO content_health_findings (category, ordinal, word, base_word, form, prompt_label, sentence_count, finnish, english_translations_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", rows)
            connection.executemany(
                "INSERT INTO learning_path_readiness (path_key, reachable_families_json, missing_profiles_json, base_without_sentences_json, blocked_families_json, warning_count) VALUES (?, ?, ?, ?, ?, ?)",
                [(item.key, json.dumps(item.reachable_families), json.dumps(item.missing_profiles), json.dumps(item.base_without_sentences), json.dumps(item.blocked_families), item.warning_count) for item in content.report.learning_path_readiness],
            )
            connection.executemany(
                "INSERT INTO learning_path_readiness_forms (path_key, ordinal, base_word, form, prompt_label, sentence_count) VALUES (?, ?, ?, ?, ?, ?)",
                [(item.key, ordinal, finding.base_word, finding.form, finding.prompt_label, finding.sentence_count) for item in content.report.learning_path_readiness for ordinal, finding in enumerate(item.under_supported_forms)],
            )
            connection.executemany(
                "INSERT INTO grammar_guides (key, kind, sentence_trigger, title, summary, examples_json, details_markdown) VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (guide.key, guide.kind, guide.sentence_trigger, guide.title, guide.summary, json.dumps(guide.examples, ensure_ascii=False), guide.details_markdown)
                    for guide in content.grammar_guides
                ],
            )
            connection.executemany(
                "INSERT INTO grammar_guide_triggers (guide_key, target_form, ordinal) VALUES (?, ?, ?)",
                [
                    (guide.key, target_form, ordinal)
                    for guide in content.grammar_guides
                    for ordinal, target_form in enumerate(guide.trigger_forms)
                ],
            )
            connection.executemany(
                "INSERT INTO grammar_guide_words (guide_key, vocabulary_id) VALUES (?, ?)",
                [
                    (guide.key, vocabulary_ids[word])
                    for guide in content.grammar_guides
                    for word in guide.target_words
                ],
            )
            connection.executemany(
                "INSERT INTO grammar_guide_government_surfaces (guide_key, surface) VALUES (?, ?)",
                [(guide.key, surface) for guide in content.grammar_guides for lemma in guide.government_lemmas for surface in content.government_verb_surfaces.get(lemma, set())],
            )
            connection.executemany(
                "INSERT INTO grammar_guide_imperative_surfaces (guide_key, surface) VALUES (?, ?)",
                list({(guide.key, surface) for guide in content.grammar_guides if guide.sentence_trigger == "imperative" for surfaces in content.imperative_verb_surfaces.values() for surface in surfaces}),
            )
            connection.executemany(
                "INSERT INTO grammar_guide_possessive_surfaces (guide_key, surface) VALUES (?, ?)",
                list({(guide.key, surface) for guide in content.grammar_guides if guide.sentence_trigger == "possessive" for surfaces in content.possessive_form_surfaces.values() for surface in surfaces}),
            )
            connection.executemany(
                "INSERT INTO grammar_guide_sentence_surfaces (guide_key, surface) VALUES (?, ?)",
                list({
                    (guide.key, surface)
                    for guide in content.grammar_guides
                    for surface in content.negative_context_surfaces.get(guide.sentence_trigger or "", set())
                    if guide.sentence_trigger in {"negative-conditional", "negative-passive", "negative-imperative"}
                }),
            )
            connection.executemany(
                "INSERT INTO grammar_guide_prerequisites (guide_key, prerequisite_guide_key) VALUES (?, ?)",
                [
                    (guide.key, prerequisite)
                    for guide in content.grammar_guides
                    for prerequisite in guide.prerequisite_guide_keys
                ],
            )
            connection.executemany(
                "INSERT INTO grammar_guide_spoken_surfaces (guide_key, surface, standard_surface) VALUES (?, ?, ?)",
                [
                    (guide.key, surface, standard)
                    for guide in content.grammar_guides if guide.sentence_trigger == "spoken"
                    for surface, standard in content.spoken_mappings.items()
                ],
            )
            connection.executemany("INSERT INTO sentences (finnish) VALUES (?)", ((finnish,) for finnish in content.sentences))
            sentence_ids = {finnish: sentence_id for sentence_id, finnish in connection.execute("SELECT id, finnish FROM sentences")}
            connection.executemany("INSERT INTO sentence_translations (sentence_id, english, ordinal) VALUES (?, ?, ?)", ((sentence_ids[finnish], english, ordinal) for finnish, translations in content.sentences.items() for ordinal, english in enumerate(translations)))
            connection.executemany("INSERT INTO sentence_tokens (token_casefold, sentence_id) VALUES (?, ?)", ((token, sentence_ids[finnish]) for finnish, sentence_tokens in content.sentence_support.tokens_by_sentence.items() for token in sentence_tokens))
            connection.executemany(
                "INSERT INTO sentence_notes (key, sentence_id, guide_key, title, summary, details_markdown) VALUES (?, ?, ?, ?, ?, ?)",
                [(note.key, sentence_ids[note.sentence], note.guide_key, note.title, note.summary, note.details_markdown) for note in content.sentence_notes],
            )
            connection.executemany("INSERT INTO reading_texts (key, title, learning_path_key, difficulty, source) VALUES (?, ?, ?, ?, ?)", ((reading_text.key, reading_text.title, reading_text.learning_path_key, reading_text.difficulty, reading_text.source) for reading_text in content.reading_texts))
            connection.executemany("INSERT INTO reading_text_paragraphs (reading_text_key, ordinal, heading, finnish) VALUES (?, ?, ?, ?)", ((reading_text.key, ordinal, heading, paragraph) for reading_text in content.reading_texts for ordinal, (heading, paragraph) in enumerate(reading_text.paragraphs)))
            connection.executemany("INSERT INTO reading_text_tokens (reading_text_key, token_casefold) VALUES (?, ?)", ((reading_text.key, token) for reading_text in content.reading_texts for token in reading_text.token_set))
            connection.executemany("INSERT INTO frequency_words (token_casefold, frequency_rank, frequency_count) VALUES (?, ?, ?)", ((token, rank, count) for rank, (token, count) in enumerate(content.frequency_words.items(), start=1)))
            connection.executemany("INSERT INTO recommendation_lemmas (surface, lemma) VALUES (?, ?)", content.recommendation_lemmas.items())
            connection.execute("INSERT INTO content_metadata (key, value) VALUES ('revision', ?)", (revision,))
            connection.execute("CREATE INDEX idx_sentence_tokens_sentence ON sentence_tokens(sentence_id)")
        if connection.execute("PRAGMA foreign_key_check").fetchall() or connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("content database integrity verification failed")


def run_import(project_root: Path = PROJECT_ROOT, *, dry_run: bool = False, progress: ProgressReporter | None = None) -> ImportReport:
    content = parse_content(project_root, progress=progress)
    data_dir = project_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    report_dir = project_root / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "import-report.md"
    if content.report.fatal_errors:
        if progress:
            progress("Writing import report")
        report_path.write_text(content.report.render(dry_run=dry_run), encoding="utf-8")
        raise ImportValidationError(content.report)
    if not dry_run:
        if progress:
            progress("Building content database")
        descriptor, temporary_name = tempfile.mkstemp(prefix="content-", suffix=".sqlite", dir=data_dir)
        os.close(descriptor)
        temporary_path = Path(temporary_name)
        try:
            _build_database(temporary_path, content, uuid.uuid4().hex)
            os.replace(temporary_path, data_dir / "content.sqlite")
        finally:
            temporary_path.unlink(missing_ok=True)
        if progress:
            progress("Content database: complete")
    elif progress:
        progress("Dry run: skipping content database build")
    if progress:
        progress("Writing import report")
    report_path.write_text(content.report.render(dry_run=dry_run), encoding="utf-8")
    return content.report


def main() -> None:
    parser = argparse.ArgumentParser(description="Build ToistoKone content database")
    parser.add_argument("--dry-run", action="store_true", help="write only the import report")
    arguments = parser.parse_args()
    try:
        report = run_import(dry_run=arguments.dry_run, progress=lambda message: print(message, file=sys.stderr, flush=True))
    except ImportValidationError as error:
        print("Import failed: content validation errors found. See reports/import-report.md.", file=sys.stderr)
        raise SystemExit(1) from error
    print("Import complete. See reports/import-report.md.")


if __name__ == "__main__":
    main()
