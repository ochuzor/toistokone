from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import tempfile
import unicodedata
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from backend.app.config import PROJECT_ROOT
from backend.sqlite import open_connection


EXCLUDED_TAGS = {"archaic", "obsolete", "rare"}
MAX_GLOSSES = 3
MEANING_CACHE_VERSION = 2
ProgressReporter = Callable[[str], None]


MEANING_CACHE_SCHEMA = """
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE lemma_glosses (lemma TEXT PRIMARY KEY, glosses_json TEXT NOT NULL);
CREATE TABLE known_lemmas (lemma TEXT PRIMARY KEY);
CREATE TABLE surface_lemmas (surface TEXT NOT NULL, lemma TEXT NOT NULL, PRIMARY KEY (surface, lemma));
CREATE TABLE normalized_surfaces (normalized_surface TEXT NOT NULL, surface TEXT NOT NULL, PRIMARY KEY (normalized_surface, surface));
CREATE TABLE indexed_surfaces (surface TEXT PRIMARY KEY);
CREATE TABLE indexed_normalized_surfaces (normalized_surface TEXT PRIMARY KEY);
CREATE INDEX idx_surface_lemmas_surface ON surface_lemmas(surface);
CREATE INDEX idx_normalized_surfaces_lookup ON normalized_surfaces(normalized_surface);
"""


def _clean_gloss(gloss: str) -> str:
    """Remove Kaikki's parenthetical editorial detail for concise review output."""
    cleaned = gloss
    while "(" in cleaned and ")" in cleaned:
        updated = re.sub(r"\([^()]*\)", "", cleaned)
        if updated == cleaned:
            break
        cleaned = updated
    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = re.sub(r"\s+([,;:.])", r"\1", cleaned)
    return cleaned.strip(" ,;:-")


@dataclass(frozen=True)
class MeaningSuggestion:
    rank: int
    lemma: str
    glosses: tuple[str, ...]


@dataclass(frozen=True)
class FormReplacement:
    surface: str
    lemma: str
    glosses: tuple[str, ...]
    known_lemma: bool


@dataclass(frozen=True)
class ManualReview:
    surface: str
    reason: str


@dataclass(frozen=True)
class LearningSetSuggestionReport:
    key: str
    title: str
    direct_suggestions: tuple[MeaningSuggestion, ...]
    form_replacements: tuple[FormReplacement, ...]
    manual_reviews: tuple[ManualReview, ...]


@dataclass(frozen=True)
class PassageWordResolution:
    surface: str
    lemma: str
    glosses: tuple[str, ...]
    known_lemma: bool


@dataclass(frozen=True)
class PassageSuggestionReport:
    source: Path
    resolutions: tuple[PassageWordResolution, ...]
    manual_reviews: tuple[ManualReview, ...]


@dataclass(frozen=True)
class WordListSuggestionReport:
    source: Path
    resolutions: tuple[PassageWordResolution, ...]
    manual_reviews: tuple[ManualReview, ...]


def _frequency_words(path: Path) -> list[str]:
    words: list[str] = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        fields = line.split()
        if len(fields) != 2:
            raise ValueError(f"{path}: line {number}: expected word and frequency count")
        word, count = fields
        if not count.isdigit() or int(count) <= 0:
            raise ValueError(f"{path}: line {number}: expected positive frequency count")
        words.append(word.casefold())
    return words


def _dictionary_words(path: Path) -> set[str]:
    words: set[str] = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.startswith("#"):
            continue
        if line.count(" - ") != 1:
            raise ValueError(f"{path}: line {number}: expected exactly one ' - ' separator")
        word, _ = line.split(" - ", 1)
        words.add(word.strip().casefold())
    return words


def _dictionary_meanings(path: Path) -> dict[str, tuple[str, ...]]:
    meanings: dict[str, tuple[str, ...]] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip() or line.startswith("#"):
            continue
        if line.count(" - ") != 1:
            raise ValueError(f"{path}: line {number}: expected exactly one ' - ' separator")
        word, meaning_text = line.split(" - ", 1)
        entries = tuple(item.strip() for item in meaning_text.split(" / ") if item.strip())
        if not word.strip() or not entries:
            raise ValueError(f"{path}: line {number}: expected a word and one or more meanings")
        meanings[word.strip().casefold()] = entries
    return meanings


def _passage_words(root: Path, source: Path) -> tuple[Path, tuple[str, ...]]:
    passages_root = (root / "passages").resolve()
    try:
        resolved = source.resolve()
    except OSError as error:
        raise ValueError(f"unable to read passage '{source}': {error}") from error
    if resolved.suffix != ".md" or not resolved.is_file() or not resolved.is_relative_to(passages_root):
        raise ValueError(f"passage must be an existing Markdown file inside {passages_root}")
    lines = resolved.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"{resolved}: expected opening '---' passage metadata")
    position = 1
    while position < len(lines) and lines[position].strip() != "---":
        position += 1
    if position == len(lines):
        raise ValueError(f"{resolved}: missing closing '---' passage metadata")
    words: OrderedDict[str, None] = OrderedDict()
    for raw_line in lines[position + 1:]:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        for token in re.findall(r"\w+", line.casefold(), re.UNICODE):
            words.setdefault(token, None)
    return resolved.relative_to(root.resolve()), tuple(words)


def _word_list_words(root: Path, source: Path) -> tuple[Path, tuple[str, ...], tuple[ManualReview, ...]]:
    resolved = source.resolve()
    if not resolved.is_file():
        raise ValueError(f"word list must be an existing file: {resolved}")
    try:
        display_path = resolved.relative_to(root.resolve())
    except ValueError:
        display_path = resolved
    words: OrderedDict[str, None] = OrderedDict()
    manual_reviews: list[ManualReview] = []
    for number, raw_line in enumerate(resolved.read_text(encoding="utf-8").splitlines(), start=1):
        word = raw_line.strip()
        if not word or word.startswith("#"):
            continue
        if any(character.isspace() for character in word):
            manual_reviews.append(ManualReview(f"line {number}: {word}", "expected one Finnish word per line"))
            continue
        words.setdefault(word.casefold(), None)
    return display_path, tuple(words), tuple(manual_reviews)


def _learning_set_words(root: Path, key: str) -> tuple[str, str, tuple[str, ...]]:
    matches: list[tuple[Path, str, tuple[str, ...]]] = []
    for path in sorted((root / "learning-sets").glob("*.md")):
        lines = path.read_text(encoding="utf-8").splitlines()
        if not lines or lines[0].strip() != "---":
            continue
        position = 1; fields: dict[str, str] = {}
        while position < len(lines):
            line = lines[position].strip(); position += 1
            if not line:
                continue
            if line == "---":
                break
            if line.startswith("id: ") and "id" not in fields:
                fields["id"] = line[4:].strip()
            else:
                raise ValueError(f"{path}: malformed learning-set metadata")
        else:
            raise ValueError(f"{path}: missing closing learning-set metadata marker")
        if fields.get("id") != key:
            continue
        title: str | None = None; words: list[str] = []; seen: set[str] = set()
        for number, raw_line in enumerate(lines[position:], start=position + 1):
            line = raw_line.strip()
            if not line:
                continue
            if title is None:
                if not line.startswith("# ") or not line[2:].strip():
                    raise ValueError(f"{path}: line {number}: expected a '# Title' heading")
                title = line[2:].strip()
            elif not line.startswith("- ") or not line[2:].strip():
                raise ValueError(f"{path}: line {number}: expected a '- word' entry")
            else:
                word = line[2:].strip()
                if word in seen:
                    raise ValueError(f"{path}: line {number}: duplicate learning-set word '{word}'")
                seen.add(word); words.append(word)
        if title is None:
            raise ValueError(f"{path}: expected a '# Title' heading")
        matches.append((path, title, tuple(words)))
    if not matches:
        raise ValueError(f"unknown learning set '{key}'")
    if len(matches) > 1:
        paths = ", ".join(str(path) for path, _, _ in matches)
        raise ValueError(f"learning-set ID '{key}' is duplicated in {paths}")
    _, title, words = matches[0]
    return key, title, words


def _normalized_surface(value: str) -> str:
    return "".join(character for character in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(character))


def _usable_glosses(entry: dict[str, object]) -> tuple[str, ...]:
    glosses: list[str] = []
    for sense in entry.get("senses", []):
        if not isinstance(sense, dict) or sense.get("form_of"):
            continue
        tags = {tag for tag in sense.get("tags", []) if isinstance(tag, str)}
        if tags.intersection(EXCLUDED_TAGS):
            continue
        for gloss in sense.get("glosses", []):
            cleaned = _clean_gloss(gloss) if isinstance(gloss, str) else ""
            if cleaned and cleaned not in glosses:
                glosses.append(cleaned)
                if len(glosses) == MAX_GLOSSES:
                    return tuple(glosses)
    return tuple(glosses)


def _meaning_cache_signature(source_path: Path) -> str:
    stat = source_path.stat()
    return f"{MEANING_CACHE_VERSION}:{stat.st_size}:{stat.st_mtime_ns}"


def _chunks(values: set[str], size: int = 900) -> list[tuple[str, ...]]:
    ordered = sorted(values)
    return [tuple(ordered[index:index + size]) for index in range(0, len(ordered), size)]


def _cache_value(path: Path, key: str) -> str | None:
    if not path.exists():
        return None
    try:
        with open_connection(path) as connection:
            row = connection.execute("SELECT value FROM metadata WHERE key = ?", (key,)).fetchone()
    except sqlite3.DatabaseError:
        return None
    return str(row[0]) if row else None


def _missing_cache_requests(cache_path: Path, surfaces: set[str], normalized_surfaces: set[str]) -> tuple[set[str], set[str]]:
    if not cache_path.exists():
        return surfaces, normalized_surfaces
    try:
        with open_connection(cache_path) as connection:
            indexed = {
                surface
                for chunk in _chunks(surfaces)
                for (surface,) in connection.execute("SELECT surface FROM indexed_surfaces WHERE surface IN (%s)" % ",".join("?" for _ in chunk), chunk)
            }
            indexed_normalized = {
                surface
                for chunk in _chunks(normalized_surfaces)
                for (surface,) in connection.execute("SELECT normalized_surface FROM indexed_normalized_surfaces WHERE normalized_surface IN (%s)" % ",".join("?" for _ in chunk), chunk)
            }
            direct_lemmas = {
                lemma
                for chunk in _chunks(surfaces.difference(indexed))
                for (lemma,) in connection.execute("SELECT lemma FROM known_lemmas WHERE lemma IN (%s)" % ",".join("?" for _ in chunk), chunk)
            }
            connection.executemany(
                "INSERT OR IGNORE INTO surface_lemmas (surface, lemma) VALUES (?, ?)",
                ((lemma, lemma) for lemma in direct_lemmas),
            )
            connection.executemany(
                "INSERT OR IGNORE INTO indexed_surfaces (surface) VALUES (?)",
                ((lemma,) for lemma in direct_lemmas),
            )
            indexed.update(direct_lemmas)
    except sqlite3.DatabaseError:
        return surfaces, normalized_surfaces
    return surfaces.difference(indexed), normalized_surfaces.difference(indexed_normalized)


def _populate_meaning_cache(
    connection: sqlite3.Connection,
    source_path: Path,
    surfaces: set[str],
    normalized_surfaces: set[str],
    *,
    include_all_glosses: bool,
    progress: ProgressReporter | None,
) -> None:
    total_bytes = source_path.stat().st_size
    processed_bytes = 0
    next_percent = 10
    gloss_batch: list[tuple[str, str]] = []
    known_lemma_batch: list[tuple[str]] = []
    lemma_batch: list[tuple[str, str]] = []
    normalized_batch: list[tuple[str, str]] = []
    with source_path.open("rb") as source:
        for raw_line in source:
            processed_bytes += len(raw_line)
            while progress and total_bytes and processed_bytes * 100 // total_bytes >= next_percent and next_percent < 100:
                progress(f"Reading Kaikki meanings: {next_percent}%")
                next_percent += 10
            try:
                entry = json.loads(raw_line)
            except json.JSONDecodeError:
                continue
            if not isinstance(entry, dict) or entry.get("lang_code") != "fi":
                continue
            word = entry.get("word")
            if not isinstance(word, str) or " " in word:
                continue
            lemma = word.casefold()
            if include_all_glosses:
                known_lemma_batch.append((lemma,))
            if include_all_glosses:
                glosses = _usable_glosses(entry)
                if glosses:
                    gloss_batch.append((lemma, json.dumps(glosses, ensure_ascii=False)))
            if lemma in surfaces:
                lemma_batch.append((lemma, lemma))
            normalized_lemma = _normalized_surface(lemma)
            if normalized_lemma in normalized_surfaces:
                normalized_batch.append((normalized_lemma, lemma))
            for form in entry.get("forms", []):
                if not isinstance(form, dict):
                    continue
                surface = form.get("form")
                source_name = form.get("source")
                tags = {tag for tag in form.get("tags", []) if isinstance(tag, str)}
                if not isinstance(surface, str) or source_name not in {"conjugation", "declension", "inflection"} or tags.intersection(EXCLUDED_TAGS):
                    continue
                surface_key = surface.casefold()
                if surface_key in surfaces:
                    lemma_batch.append((surface_key, lemma))
                normalized_form = _normalized_surface(surface_key)
                if normalized_form in normalized_surfaces:
                    normalized_batch.append((normalized_form, surface_key))
            if len(gloss_batch) >= 2_000:
                connection.executemany("INSERT OR IGNORE INTO lemma_glosses (lemma, glosses_json) VALUES (?, ?)", gloss_batch)
                gloss_batch.clear()
            if len(known_lemma_batch) >= 2_000:
                connection.executemany("INSERT OR IGNORE INTO known_lemmas (lemma) VALUES (?)", known_lemma_batch)
                known_lemma_batch.clear()
            if len(lemma_batch) >= 2_000:
                connection.executemany("INSERT OR IGNORE INTO surface_lemmas (surface, lemma) VALUES (?, ?)", lemma_batch)
                lemma_batch.clear()
            if len(normalized_batch) >= 2_000:
                connection.executemany("INSERT OR IGNORE INTO normalized_surfaces (normalized_surface, surface) VALUES (?, ?)", normalized_batch)
                normalized_batch.clear()
    if gloss_batch:
        connection.executemany("INSERT OR IGNORE INTO lemma_glosses (lemma, glosses_json) VALUES (?, ?)", gloss_batch)
    if known_lemma_batch:
        connection.executemany("INSERT OR IGNORE INTO known_lemmas (lemma) VALUES (?)", known_lemma_batch)
    if lemma_batch:
        connection.executemany("INSERT OR IGNORE INTO surface_lemmas (surface, lemma) VALUES (?, ?)", lemma_batch)
    if normalized_batch:
        connection.executemany("INSERT OR IGNORE INTO normalized_surfaces (normalized_surface, surface) VALUES (?, ?)", normalized_batch)
    connection.executemany("INSERT OR IGNORE INTO indexed_surfaces (surface) VALUES (?)", ((surface,) for surface in surfaces))
    connection.executemany("INSERT OR IGNORE INTO indexed_normalized_surfaces (normalized_surface) VALUES (?)", ((surface,) for surface in normalized_surfaces))


def _load_cached_meanings(
    cache_path: Path, surfaces: set[str], normalized_surfaces: set[str],
) -> tuple[dict[str, tuple[str, ...]], dict[str, set[str]], dict[str, set[str]]]:
    lemmas_by_surface: dict[str, set[str]] = {}
    surfaces_by_normalized: dict[str, set[str]] = {}
    with open_connection(cache_path) as connection:
        for chunk in _chunks(surfaces):
            for surface, lemma in connection.execute(
                "SELECT surface, lemma FROM surface_lemmas WHERE surface IN (%s)" % ",".join("?" for _ in chunk), chunk
            ):
                lemmas_by_surface.setdefault(surface, set()).add(lemma)
        for chunk in _chunks(normalized_surfaces):
            for normalized_surface, surface in connection.execute(
                "SELECT normalized_surface, surface FROM normalized_surfaces WHERE normalized_surface IN (%s)" % ",".join("?" for _ in chunk), chunk
            ):
                surfaces_by_normalized.setdefault(normalized_surface, set()).add(surface)
        requested_lemmas = {lemma for lemmas in lemmas_by_surface.values() for lemma in lemmas}
        glosses_by_lemma = {
            lemma: tuple(json.loads(glosses_json))
            for chunk in _chunks(requested_lemmas)
            for lemma, glosses_json in connection.execute(
                "SELECT lemma, glosses_json FROM lemma_glosses WHERE lemma IN (%s)" % ",".join("?" for _ in chunk), chunk
            )
        }
    return glosses_by_lemma, lemmas_by_surface, surfaces_by_normalized


def _meaning_lookup(
    root: Path,
    surfaces: set[str],
    *,
    normalized_surfaces: set[str] | None = None,
    progress: ProgressReporter | None = None,
) -> tuple[dict[str, tuple[str, ...]], dict[str, set[str]], dict[str, set[str]]]:
    """Resolve requested surfaces through a source-signatured, disposable Kaikki cache."""
    source_path = root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl"
    cache_path = root / "data" / "kaikki-meanings.sqlite"
    requested_surfaces = {surface.casefold() for surface in surfaces}
    requested_normalized = normalized_surfaces or set()
    signature = _meaning_cache_signature(source_path)
    cache_is_current = _cache_value(cache_path, "source_signature") == signature
    if not cache_is_current:
        if progress:
            progress("Kaikki meaning cache: rebuilding")
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary_name = tempfile.mkstemp(prefix="kaikki-meanings-", suffix=".tmp", dir=cache_path.parent)
        os.close(descriptor)
        Path(temporary_name).unlink(missing_ok=True)
        try:
            with open_connection(temporary_name) as connection:
                connection.execute("PRAGMA journal_mode = OFF")
                connection.executescript(MEANING_CACHE_SCHEMA)
                _populate_meaning_cache(connection, source_path, requested_surfaces, requested_normalized, include_all_glosses=True, progress=progress)
                connection.execute("INSERT INTO metadata (key, value) VALUES ('source_signature', ?)", (signature,))
            Path(temporary_name).replace(cache_path)
        finally:
            Path(temporary_name).unlink(missing_ok=True)
        if progress:
            progress("Kaikki meaning cache: complete")
    else:
        missing_surfaces, missing_normalized = _missing_cache_requests(cache_path, requested_surfaces, requested_normalized)
        if missing_surfaces or missing_normalized:
            if progress:
                progress(f"Kaikki meaning cache: indexing {len(missing_surfaces) + len(missing_normalized):,} new lookups")
            with open_connection(cache_path) as connection:
                _populate_meaning_cache(connection, source_path, missing_surfaces, missing_normalized, include_all_glosses=False, progress=progress)
            if progress:
                progress("Kaikki meaning cache: complete")
        elif progress:
            progress("Kaikki meaning cache: reusing existing index")
    return _load_cached_meanings(cache_path, requested_surfaces, requested_normalized)


def generate_suggestions(frequency_path: Path, dictionary_path: Path, kaikki_path: Path, limit: int = 500, progress: ProgressReporter | None = None) -> list[MeaningSuggestion]:
    if limit <= 0:
        raise ValueError("limit must be positive")
    if progress: progress("Reading frequency list")
    frequency = _frequency_words(frequency_path)
    ranks = {word: rank for rank, word in enumerate(frequency, start=1)}
    if progress: progress("Reading dictionary")
    known = _dictionary_words(dictionary_path)
    candidates = set(frequency).difference(known)
    if progress: progress("Reading Kaikki meanings")
    root = kaikki_path.parent.parent
    glosses_by_lemma, surfaces, _ = _meaning_lookup(root, candidates, progress=progress)
    suggestions: OrderedDict[str, MeaningSuggestion] = OrderedDict()
    for surface in frequency:
        lemmas = surfaces.get(surface, set())
        if len(lemmas) != 1:
            continue
        lemma = next(iter(lemmas))
        if lemma in known or lemma in suggestions or lemma not in glosses_by_lemma:
            continue
        suggestions[lemma] = MeaningSuggestion(ranks[surface], lemma, glosses_by_lemma[lemma])
        if len(suggestions) == limit:
            break
    return list(suggestions.values())


def generate_learning_set_suggestions(root: Path, learning_set_key: str, progress: ProgressReporter | None = None) -> LearningSetSuggestionReport:
    if progress: progress("Reading learning set")
    key, title, words = _learning_set_words(root, learning_set_key)
    if progress: progress("Reading dictionary")
    known = _dictionary_words(root / "dictionary.txt")
    missing = [word.casefold() for word in words if word.casefold() not in known]
    missing_set = set(missing)
    normalized_missing = {_normalized_surface(word) for word in missing}
    if progress: progress("Reading Kaikki meanings")
    glosses_by_lemma, lemmas_by_surface, surfaces_by_normalized = _meaning_lookup(
        root, missing_set, normalized_surfaces=normalized_missing, progress=progress,
    )

    direct: list[MeaningSuggestion] = []; replacements: list[FormReplacement] = []; manual: list[ManualReview] = []
    suggested_lemmas: set[str] = set()
    for ordinal, original in enumerate(words, start=1):
        surface = original.casefold()
        if surface in known:
            continue
        if " " in original:
            manual.append(ManualReview(original, "multi-word expression; add or translate it deliberately"))
            continue
        glosses = glosses_by_lemma.get(surface)
        if glosses:
            direct.append(MeaningSuggestion(ordinal, surface, glosses)); suggested_lemmas.add(surface)
            continue
        lemmas = lemmas_by_surface.get(surface, set())
        usable_lemmas = sorted(lemma for lemma in lemmas if lemma in glosses_by_lemma)
        if len(usable_lemmas) == 1:
            lemma = usable_lemmas[0]
            replacements.append(FormReplacement(original, lemma, glosses_by_lemma[lemma], lemma in known))
            suggested_lemmas.add(lemma)
            continue
        normalized_matches = sorted(surfaces_by_normalized.get(_normalized_surface(surface), set()))
        if len(normalized_matches) == 1 and normalized_matches[0] != surface:
            candidate = normalized_matches[0]
            manual.append(ManualReview(original, f"likely spelling or diacritic variant of '{candidate}'; review and correct the learning set"))
        elif len(usable_lemmas) > 1:
            manual.append(ManualReview(original, "matches multiple Kaikki base words; choose the intended word manually"))
        else:
            manual.append(ManualReview(original, "no usable Kaikki meaning match"))
    return LearningSetSuggestionReport(key, title, tuple(direct), tuple(replacements), tuple(manual))


def generate_passage_suggestions(root: Path, passage_path: Path, progress: ProgressReporter | None = None) -> PassageSuggestionReport:
    if progress:
        progress("Reading passage")
    source, surfaces = _passage_words(root, passage_path if passage_path.is_absolute() else root / passage_path)
    if progress:
        progress("Reading dictionary")
    dictionary = _dictionary_meanings(root / "dictionary.txt")
    lookup_surfaces = set(surfaces)
    lookup_surfaces.update(surface[:-2] for surface in surfaces if len(surface) > 2 and surface.endswith(("ko", "kö")))
    if progress:
        progress("Reading Kaikki meanings")
    glosses_by_lemma, lemmas_by_surface, _ = _meaning_lookup(root, lookup_surfaces, progress=progress)

    resolutions: list[PassageWordResolution] = []
    manual_reviews: list[ManualReview] = []
    for surface in surfaces:
        candidate_surfaces = [surface]
        if len(surface) > 2 and surface.endswith(("ko", "kö")):
            candidate_surfaces.append(surface[:-2])
        candidates = sorted({
            lemma for candidate_surface in candidate_surfaces for lemma in lemmas_by_surface.get(candidate_surface, set())
            if lemma in dictionary or lemma in glosses_by_lemma
        })
        if len(candidates) == 1:
            lemma = candidates[0]
            meanings = dictionary[lemma] if lemma in dictionary else glosses_by_lemma[lemma]
            resolutions.append(PassageWordResolution(surface, lemma, meanings, lemma in dictionary))
        elif len(known_candidates := [lemma for lemma in candidates if lemma in dictionary]) == 1:
            lemma = known_candidates[0]
            resolutions.append(PassageWordResolution(surface, lemma, dictionary[lemma], True))
        elif surface in dictionary:
            # A passage may use a word which Kaikki also analyses as forms of
            # several other lemmas.  The user's explicit dictionary entry is
            # the authoritative choice for this report.
            resolutions.append(PassageWordResolution(surface, surface, dictionary[surface], True))
        elif len(candidates) > 1:
            manual_reviews.append(ManualReview(surface, "matches multiple Kaikki base words; choose the intended word manually"))
        elif surface in glosses_by_lemma:
            resolutions.append(PassageWordResolution(surface, surface, glosses_by_lemma[surface], False))
        else:
            manual_reviews.append(ManualReview(surface, "no usable Kaikki base-word meaning match"))
    return PassageSuggestionReport(source, tuple(resolutions), tuple(manual_reviews))


def generate_word_list_suggestions(root: Path, word_list_path: Path, progress: ProgressReporter | None = None) -> WordListSuggestionReport:
    if progress:
        progress("Reading word list")
    source, surfaces, invalid_lines = _word_list_words(root, word_list_path if word_list_path.is_absolute() else root / word_list_path)
    if progress:
        progress("Reading dictionary")
    dictionary = _dictionary_meanings(root / "dictionary.txt")
    lookup_surfaces = set(surfaces)
    lookup_surfaces.update(surface[:-2] for surface in surfaces if len(surface) > 2 and surface.endswith(("ko", "kö")))
    if progress:
        progress("Reading Kaikki meanings")
    glosses_by_lemma, lemmas_by_surface, _ = _meaning_lookup(root, lookup_surfaces, progress=progress)

    resolutions: list[PassageWordResolution] = []
    manual_reviews = list(invalid_lines)
    for surface in surfaces:
        candidate_surfaces = [surface]
        if len(surface) > 2 and surface.endswith(("ko", "kö")):
            candidate_surfaces.append(surface[:-2])
        candidates = sorted({
            lemma for candidate_surface in candidate_surfaces for lemma in lemmas_by_surface.get(candidate_surface, set())
            if lemma in dictionary or lemma in glosses_by_lemma
        })
        if len(candidates) == 1:
            lemma = candidates[0]
            meanings = dictionary[lemma] if lemma in dictionary else glosses_by_lemma[lemma]
            resolutions.append(PassageWordResolution(surface, lemma, meanings, lemma in dictionary))
        elif len(known_candidates := [lemma for lemma in candidates if lemma in dictionary]) == 1:
            lemma = known_candidates[0]
            resolutions.append(PassageWordResolution(surface, lemma, dictionary[lemma], True))
        elif surface in dictionary:
            resolutions.append(PassageWordResolution(surface, surface, dictionary[surface], True))
        elif len(candidates) > 1:
            manual_reviews.append(ManualReview(surface, "matches multiple Kaikki base words; choose the intended word manually"))
        elif surface in glosses_by_lemma:
            resolutions.append(PassageWordResolution(surface, surface, glosses_by_lemma[surface], False))
        else:
            manual_reviews.append(ManualReview(surface, "no usable Kaikki base-word meaning match"))
    return WordListSuggestionReport(source, tuple(resolutions), tuple(manual_reviews))


def render_suggestions(suggestions: list[MeaningSuggestion], limit: int) -> str:
    lines = ["# Kaikki meaning suggestions", "", f"Generated review list: up to {limit} dictionary-missing Finnish lemmas, ordered by frequency.", "", "Review each entry before manually adding it to `dictionary.txt`.", ""]
    lines.extend(f"- {item.lemma} — {' / '.join(item.glosses)} _(frequency rank #{item.rank})_" for item in suggestions)
    return "\n".join(lines) + "\n"


def render_dictionary_lines(suggestions: list[MeaningSuggestion]) -> str:
    """Render review-approved candidates in the existing dictionary input format."""
    return "\n".join(f"{item.lemma} - {' / '.join(item.glosses)}" for item in suggestions) + "\n"


def render_learning_set_suggestions(report: LearningSetSuggestionReport) -> str:
    lines = [
        f"# Kaikki meaning suggestions — {report.title}", "",
        "Review every entry before editing `dictionary.txt` or the learning set.", "",
        "## Suggested dictionary entries", "",
    ]
    lines.extend(f"- {item.lemma} — {' / '.join(item.glosses)}" for item in report.direct_suggestions)
    if not report.direct_suggestions:
        lines.append("- None")
    lines.extend(["", "## Use a base word instead", ""])
    for item in report.form_replacements:
        status = "already in dictionary" if item.known_lemma else f"add `{item.lemma}` to the dictionary"
        lines.append(f"- {item.surface} → {item.lemma} — {' / '.join(item.glosses)} _({status}; then replace the learning-set entry)_")
    if not report.form_replacements:
        lines.append("- None")
    lines.extend(["", "## Manual review needed", ""])
    lines.extend(f"- {item.surface} — {item.reason}" for item in report.manual_reviews)
    if not report.manual_reviews:
        lines.append("- None")
    return "\n".join(lines) + "\n"


def render_learning_set_dictionary_lines(report: LearningSetSuggestionReport) -> str:
    suggestions = list(report.direct_suggestions)
    existing = {item.lemma for item in suggestions}
    for item in report.form_replacements:
        if not item.known_lemma and item.lemma not in existing:
            suggestions.append(MeaningSuggestion(0, item.lemma, item.glosses)); existing.add(item.lemma)
    return render_dictionary_lines(suggestions)


def render_passage_suggestions(report: PassageSuggestionReport) -> str:
    known: OrderedDict[str, tuple[str, ...]] = OrderedDict()
    suggestions: OrderedDict[str, tuple[str, ...]] = OrderedDict()
    for item in report.resolutions:
        (known if item.known_lemma else suggestions).setdefault(item.lemma, item.glosses)
    lines = [f"# Source: {report.source}", "", "# Already in dictionary", ""]
    lines.extend(f"{lemma} - {' / '.join(glosses)}" for lemma, glosses in known.items())
    if not known:
        lines.append("None")
    lines.extend(["", "# Suggested additions — review before copying", ""])
    lines.extend(f"{lemma} - {' / '.join(glosses)}" for lemma, glosses in suggestions.items())
    if not suggestions:
        lines.append("None")
    if report.manual_reviews:
        lines.extend(["", "# Manual review needed", ""])
        lines.extend(f"- {item.surface} — {item.reason}" for item in report.manual_reviews)
    return "\n".join(lines) + "\n"


def render_word_list_suggestions(report: WordListSuggestionReport) -> str:
    return render_passage_suggestions(PassageSuggestionReport(report.source, report.resolutions, report.manual_reviews))


def _passage_output_stem(source: Path) -> str:
    return "passage-vocabulary-" + "-".join(source.relative_to("passages").with_suffix("").parts)


def _word_list_output_stem(source: Path) -> str:
    return "word-list-vocabulary-" + re.sub(r"[^a-z0-9]+", "-", source.stem.casefold()).strip("-")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate reviewable Kaikki meaning suggestions")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--limit", type=int, default=500, help="number of frequency-ranked suggestions to generate (default: 500)")
    mode.add_argument("--learning-set", help="generate suggestions for every missing entry in this learning-set ID")
    mode.add_argument("--passage", type=Path, help="generate vocabulary suggestions for one Markdown passage under passages/")
    mode.add_argument("--words", type=Path, help="generate vocabulary suggestions for one-word-per-line input file")
    arguments = parser.parse_args()
    root = PROJECT_ROOT
    reports = root / "reports"
    if arguments.learning_set:
        report = generate_learning_set_suggestions(root, arguments.learning_set, progress=lambda message: print(message, flush=True))
        output = reports / f"kaikki-meaning-suggestions-{report.key}.md"
        dictionary_output = reports / f"kaikki-meaning-suggestions-{report.key}.txt"
        rendered = render_learning_set_suggestions(report); dictionary_lines = render_learning_set_dictionary_lines(report)
    elif arguments.passage:
        report = generate_passage_suggestions(root, arguments.passage, progress=lambda message: print(message, flush=True))
        stem = _passage_output_stem(report.source)
        output = reports / f"{stem}.md"
        dictionary_output = None
        rendered = render_passage_suggestions(report)
    elif arguments.words:
        report = generate_word_list_suggestions(root, arguments.words, progress=lambda message: print(message, flush=True))
        output = reports / f"{_word_list_output_stem(report.source)}.md"
        dictionary_output = None
        rendered = render_word_list_suggestions(report)
    else:
        suggestions = generate_suggestions(root / "frequency" / "fi_50k.txt", root / "dictionary.txt", root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl", arguments.limit, progress=lambda message: print(message, flush=True))
        output = reports / "kaikki-meaning-suggestions.md"
        dictionary_output = reports / "kaikki-meaning-suggestions.txt"
        rendered = render_suggestions(suggestions, arguments.limit); dictionary_lines = render_dictionary_lines(suggestions)
    output.parent.mkdir(parents=True, exist_ok=True)
    print("Writing review file", flush=True)
    output.write_text(rendered, encoding="utf-8")
    if dictionary_output is not None:
        dictionary_output.write_text(dictionary_lines, encoding="utf-8")
        print(f"Wrote review files to {output.relative_to(root)} and {dictionary_output.relative_to(root)}.")
    else:
        print(f"Wrote review file to {output.relative_to(root)}.")


if __name__ == "__main__":
    main()
