from __future__ import annotations

import json
import hashlib
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from .sqlite import open_connection


INDEX_SCHEMA = """
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE candidates (
    lemma TEXT NOT NULL,
    profile TEXT NOT NULL,
    slot TEXT NOT NULL,
    form TEXT NOT NULL,
    source_order INTEGER NOT NULL
);
CREATE TABLE imperative_surfaces (lemma TEXT NOT NULL, surface TEXT NOT NULL, PRIMARY KEY (lemma, surface));
CREATE TABLE possessive_surfaces (lemma TEXT NOT NULL, surface TEXT NOT NULL, PRIMARY KEY (lemma, surface));
CREATE TABLE negative_context_surfaces (lemma TEXT NOT NULL, category TEXT NOT NULL, surface TEXT NOT NULL, PRIMARY KEY (lemma, category, surface));
CREATE TABLE indexed_requests (lemma TEXT PRIMARY KEY, imperative_requested INTEGER NOT NULL CHECK (imperative_requested IN (0, 1)));
CREATE INDEX idx_candidates_lookup ON candidates(lemma, profile, slot, source_order);
"""
LOCATOR_SCHEMA = """
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE entry_locations (
    lookup_kind TEXT NOT NULL CHECK (lookup_kind IN ('word', 'template')),
    lookup_value TEXT NOT NULL,
    byte_offset INTEGER NOT NULL,
    source_order INTEGER NOT NULL,
    PRIMARY KEY (lookup_kind, lookup_value, byte_offset)
);
CREATE INDEX idx_entry_locations_lookup ON entry_locations(lookup_kind, lookup_value, source_order);
"""
INDEX_VERSION = 21
LOCATOR_VERSION = 1
RECOMMENDATION_INDEX_VERSION = 5
PRONOUN_TEMPLATE_PREFIX = "fi-decl-pron/"
PERSONAL_PRONOUNS = frozenset({"minä", "sinä", "hän", "me", "te", "he"})
PERSONAL_PRONOUN_ACCUSATIVE_SLOT = ("accusative", "Akkusatiivi", {"accusative"})
PLURAL_NOMINAL_POS = frozenset({"noun", "adj", "pron", "det", "num"})
PLURAL_PARTITIVE_SLOT = ("partitive-plural", "Partitiivi, monikko (mitä?)", {"partitive", "plural"})
PLURAL_GENITIVE_SLOT = ("genitive-plural", "Genetiivi, monikko (minkä?)", {"genitive", "plural"})
ORDINARY_PLURAL_LOCAL_SLOTS = (
    ("inessive-plural", "Inessiivi, monikko (missä?)", {"inessive", "plural"}),
    ("elative-plural", "Elatiivi, monikko (mistä?)", {"elative", "plural"}),
    ("illative-plural", "Illatiivi, monikko (mihin?)", {"illative", "plural"}),
    ("adessive-plural", "Adessiivi, monikko (millä?)", {"adessive", "plural"}),
    ("ablative-plural", "Ablatiivi, monikko (miltä?)", {"ablative", "plural"}),
    ("allative-plural", "Allatiivi, monikko (mille?)", {"allative", "plural"}),
)

NOMINAL_SLOTS = (
    ("nominative-plural", "Nominatiivi, monikko (mitkä?)", {"nominative", "plural"}),
    ("genitive", "Genetiivi (minkä?)", {"genitive", "singular"}),
    ("partitive", "Partitiivi (mitä?)", {"partitive", "singular"}),
    ("inessive", "Inessiivi (missä?)", {"inessive", "singular"}),
    ("elative", "Elatiivi (mistä?)", {"elative", "singular"}),
    ("illative", "Illatiivi (mihin?)", {"illative", "singular"}),
    ("adessive", "Adessiivi (millä?)", {"adessive", "singular"}),
    ("ablative", "Ablatiivi (miltä?)", {"ablative", "singular"}),
    ("allative", "Allatiivi (mille?)", {"allative", "singular"}),
    ("essive", "Essiivi (minä?)", {"essive", "singular"}),
    ("translative", "Translatiivi (miksi?)", {"translative", "singular"}),
)
NOMINAL_PLURAL_SLOTS = (
    ("nominative", "Nominatiivi, monikko (mitkä?)", {"nominative", "plural"}),
    ("genitive", "Genetiivi, monikko (minkä?)", {"genitive", "plural"}),
    ("partitive", "Partitiivi, monikko (mitä?)", {"partitive", "plural"}),
    ("inessive", "Inessiivi, monikko (missä?)", {"inessive", "plural"}),
    ("elative", "Elatiivi, monikko (mistä?)", {"elative", "plural"}),
    ("illative", "Illatiivi, monikko (mihin?)", {"illative", "plural"}),
    ("adessive", "Adessiivi, monikko (millä?)", {"adessive", "plural"}),
    ("ablative", "Ablatiivi, monikko (miltä?)", {"ablative", "plural"}),
    ("allative", "Allatiivi, monikko (mille?)", {"allative", "plural"}),
)
VERB_SLOTS = (
    ("present-1sg", "minä ____", {"indicative", "present", "first-person", "singular"}),
    ("present-2sg", "sinä ____", {"indicative", "present", "second-person", "singular"}),
    ("present-3sg", "hän ____", {"indicative", "present", "third-person", "singular"}),
    ("present-1pl", "me ____", {"indicative", "present", "first-person", "plural"}),
    ("present-2pl", "te ____", {"indicative", "present", "second-person", "plural"}),
    ("present-3pl", "he ____", {"indicative", "present", "third-person", "plural"}),
    ("past-1sg", "minä ____", {"indicative", "past", "first-person", "singular"}),
    ("past-2sg", "sinä ____", {"indicative", "past", "second-person", "singular"}),
    ("past-3sg", "hän ____", {"indicative", "past", "third-person", "singular"}),
    ("past-1pl", "me ____", {"indicative", "past", "first-person", "plural"}),
    ("past-2pl", "te ____", {"indicative", "past", "second-person", "plural"}),
    ("past-3pl", "he ____", {"indicative", "past", "third-person", "plural"}),
    ("conditional-1sg", "minä ____", {"conditional", "present", "first-person", "singular"}),
    ("conditional-2sg", "sinä ____", {"conditional", "present", "second-person", "singular"}),
    ("conditional-3sg", "hän ____", {"conditional", "present", "third-person", "singular"}),
    ("conditional-1pl", "me ____", {"conditional", "present", "first-person", "plural"}),
    ("conditional-2pl", "te ____", {"conditional", "present", "second-person", "plural"}),
    ("conditional-3pl", "he ____", {"conditional", "present", "third-person", "plural"}),
)
NEGATIVE_PRESENT_VERB_SLOTS = (
    ("negative-present-1sg", "minä ____", {"indicative", "negative", "present", "first-person", "singular"}),
    ("negative-present-2sg", "sinä ____", {"indicative", "negative", "present", "second-person", "singular"}),
    ("negative-present-3sg", "hän ____", {"indicative", "negative", "present", "third-person", "singular"}),
    ("negative-present-1pl", "me ____", {"indicative", "negative", "present", "first-person", "plural"}),
    ("negative-present-2pl", "te ____", {"indicative", "negative", "present", "second-person", "plural"}),
    ("negative-present-3pl", "he ____", {"indicative", "negative", "present", "third-person", "plural"}),
)
NEGATIVE_PAST_VERB_SLOTS = (
    ("negative-past-1sg", "minä ____", {"indicative", "negative", "past", "first-person", "singular"}),
    ("negative-past-2sg", "sinä ____", {"indicative", "negative", "past", "second-person", "singular"}),
    ("negative-past-3sg", "hän ____", {"indicative", "negative", "past", "third-person", "singular"}),
    ("negative-past-1pl", "me ____", {"indicative", "negative", "past", "first-person", "plural"}),
    ("negative-past-2pl", "te ____", {"indicative", "negative", "past", "second-person", "plural"}),
    ("negative-past-3pl", "he ____", {"indicative", "negative", "past", "third-person", "plural"}),
)
PRESENT_PASSIVE_SLOT = ("present-passive", "passiivi ____", {"indicative", "present", "passive"})
ADJECTIVE_COMPARISON_SLOTS = (("comparative", "Comparative", {"comparative"}), ("superlative", "Superlative", {"superlative"}))
DISALLOWED_TAGS = {"rare", "possessive", "singular-possessive", "plural-possessive", "negative", "passive", "connegative", "accusative"}
NORMALIZABLE_NOMINAL_TAGS = {"nominative", "genitive", "partitive", "inessive", "elative", "illative", "adessive", "ablative", "allative", "essive", "translative", "abessive", "instructive", "comitative"}


@dataclass(frozen=True)
class GeneratedForm:
    card_key: str
    form: str
    profile: str
    prompt_label: str


def _source_signature(path: Path, version: int) -> str:
    stat = path.stat()
    return f"{version}:{stat.st_size}:{stat.st_mtime_ns}"


def _slots_for(
    form: dict[str, object], *, plural_nominal: bool = False, allow_personal_pronoun_accusative: bool = False,
    allow_plural_partitive: bool = False, allow_plural_genitive: bool = False, allow_ordinary_plural_locals: bool = False, allow_adjective_comparison: bool = False,
) -> list[tuple[str, str, str]]:
    text = form.get("form")
    source = form.get("source")
    raw_tags = form.get("tags", [])
    if not isinstance(text, str) or not isinstance(raw_tags, list):
        return []
    tags = {tag for tag in raw_tags if isinstance(tag, str)}
    if not text or text == "-":
        return []
    if source == "conjugation" and "negative" in tags:
        if len(text.split()) != 2 or tags.intersection({"conditional", "passive", "perfect", "pluperfect", "imperative", "potential"}):
            return []
        return [
            ("verb", slot, label)
            for slot, label, required in (NEGATIVE_PAST_VERB_SLOTS if "past" in tags else NEGATIVE_PRESENT_VERB_SLOTS)
            if required.issubset(tags)
        ]
    if " " in text or tags.intersection(DISALLOWED_TAGS - {"accusative", "passive"}):
        return []
    if allow_adjective_comparison:
        comparison = [(slot, label) for slot, label, required in ADJECTIVE_COMPARISON_SLOTS if required.issubset(tags)]
        if comparison:
            return [("adjective-comparison", slot, label) for slot, label in comparison]
    if not isinstance(source, str):
        return []
    is_nominal = source in {"declension", "inflection"}
    slots = NOMINAL_PLURAL_SLOTS if is_nominal and plural_nominal else NOMINAL_SLOTS if is_nominal else VERB_SLOTS if source == "conjugation" else ()
    profile = "nominal-plural" if is_nominal and plural_nominal else "nominal" if is_nominal else "verb" if source == "conjugation" else ""
    if "accusative" in tags:
        slot, label, _ = PERSONAL_PRONOUN_ACCUSATIVE_SLOT
        return [(profile, slot, label)] if is_nominal and allow_personal_pronoun_accusative else []
    if "passive" in tags:
        slot, label, required = PRESENT_PASSIVE_SLOT
        return [("verb", slot, label)] if source == "conjugation" and required.issubset(tags) else []
    if is_nominal and not plural_nominal and allow_plural_partitive:
        slots = (*slots, PLURAL_PARTITIVE_SLOT)
    if is_nominal and not plural_nominal and allow_plural_genitive:
        slots = (*slots, PLURAL_GENITIVE_SLOT)
    if is_nominal and not plural_nominal and allow_ordinary_plural_locals:
        slots = (*slots, *ORDINARY_PLURAL_LOCAL_SLOTS)
    return [(profile, slot, label) for slot, label, required in slots if required.issubset(tags)]


def _is_normalizable_form(source: str, tags: set[str]) -> bool:
    return source == "conjugation" or (source in {"declension", "inflection"} and bool(tags.intersection(NORMALIZABLE_NOMINAL_TAGS)))


def _owned_lemmas(entry: dict[str, object], lemmas: set[str]) -> set[str]:
    """Return requested lemmas represented by a Kaikki entry.

    Finnish pronouns may be inflected on a related entry.  For example, the
    entry headed by ``ne`` declares the ``fi-decl-pron/se`` template and
    contains the singular forms of ``se``.
    """
    owned: set[str] = set()
    word = entry.get("word")
    if isinstance(word, str) and word.casefold() in lemmas:
        owned.add(word.casefold())
    templates = entry.get("inflection_templates", [])
    if not isinstance(templates, list):
        return owned
    for template in templates:
        if not isinstance(template, dict):
            continue
        name = template.get("name")
        if not isinstance(name, str) or not name.startswith(PRONOUN_TEMPLATE_PREFIX):
            continue
        lemma = name.removeprefix(PRONOUN_TEMPLATE_PREFIX).casefold()
        if lemma in lemmas:
            owned.add(lemma)
    return owned


def _is_pronoun_entry(entry: dict[str, object]) -> bool:
    if entry.get("pos") == "pron":
        return True
    templates = entry.get("inflection_templates", [])
    return isinstance(templates, list) and any(
        isinstance(template, dict)
        and isinstance(template.get("name"), str)
        and template["name"].startswith("fi-decl-pron")
        for template in templates
    )


def _pronoun_owners(entry: dict[str, object], lemmas: set[str]) -> dict[str, str]:
    """Map requested pronoun lemmas to the number of their nominative form."""
    owners: dict[str, str] = {}
    for raw_form in entry.get("forms", []):
        if not isinstance(raw_form, dict):
            continue
        form = raw_form.get("form")
        source = raw_form.get("source")
        raw_tags = raw_form.get("tags", [])
        if not isinstance(form, str) or source not in {"declension", "inflection"} or not isinstance(raw_tags, list):
            continue
        tags = {tag for tag in raw_tags if isinstance(tag, str)}
        if "nominative" not in tags:
            continue
        number = "singular" if "singular" in tags else "plural" if "plural" in tags else None
        lemma = form.casefold()
        if number and lemma in lemmas:
            owners[lemma] = number
    return owners


def _report_scan_progress(progress: Callable[[str], None] | None, label: str, processed_bytes: int, total_bytes: int, next_percent: int) -> int:
    if progress is None or total_bytes <= 0:
        return next_percent
    percent = processed_bytes * 100 // total_bytes
    while percent >= next_percent and next_percent < 100:
        progress(f"{label}: {next_percent}%")
        next_percent += 10
    return next_percent


@dataclass(frozen=True)
class KaikkiIndexUpdate:
    form_index_updated: bool
    locator_rebuilt: bool


_JSON_STRING = r'"(?:\\.|[^"\\])*"'
_WORD_FIELD = re.compile(r'"word"\s*:\s*(' + _JSON_STRING + r')')
_NAME_FIELD = re.compile(r'"name"\s*:\s*(' + _JSON_STRING + r')')
_FINNISH_ENTRY = re.compile(r'"lang_code"\s*:\s*"fi"')


def _metadata_value(path: Path, key: str) -> str | None:
    try:
        with open_connection(path) as connection:
            row = connection.execute("SELECT value FROM metadata WHERE key = ?", (key,)).fetchone()
    except sqlite3.DatabaseError:
        return None
    return row[0] if row else None


def _ensure_entry_locator(source_path: Path, locator_path: Path, progress: Callable[[str], None] | None) -> bool:
    signature = _source_signature(source_path, LOCATOR_VERSION)
    if locator_path.exists() and _metadata_value(locator_path, "source_signature") == signature:
        if progress:
            progress("Kaikki entry locator: reusing existing locator")
        return False

    if progress:
        progress("Kaikki entry locator: building")
    temporary_path = locator_path.with_suffix(".tmp")
    temporary_path.unlink(missing_ok=True)
    try:
        with open_connection(temporary_path) as connection:
            connection.execute("PRAGMA journal_mode = OFF")
            connection.executescript(LOCATOR_SCHEMA)
            batch: list[tuple[str, str, int, int]] = []
            total_bytes = source_path.stat().st_size
            next_percent = 10
            with source_path.open("rb") as source:
                source_order = 0
                while line := source.readline():
                    offset = source.tell() - len(line)
                    next_percent = _report_scan_progress(progress, "Kaikki entry locator", source.tell(), total_bytes, next_percent)
                    text = line.decode("utf-8")
                    if not _FINNISH_ENTRY.search(text):
                        source_order += 1
                        continue
                    word_match = _WORD_FIELD.search(text)
                    if word_match:
                        try:
                            word = json.loads(word_match.group(1))
                        except json.JSONDecodeError:
                            word = None
                        if isinstance(word, str):
                            batch.append(("word", word.casefold(), offset, source_order))
                    for name_match in _NAME_FIELD.finditer(text):
                        try:
                            name = json.loads(name_match.group(1))
                        except json.JSONDecodeError:
                            continue
                        if isinstance(name, str) and name.startswith(PRONOUN_TEMPLATE_PREFIX):
                            batch.append(("template", name.casefold(), offset, source_order))
                    if len(batch) >= 10_000:
                        connection.executemany(
                            "INSERT OR IGNORE INTO entry_locations (lookup_kind, lookup_value, byte_offset, source_order) VALUES (?, ?, ?, ?)", batch
                        )
                        batch.clear()
                    source_order += 1
            if batch:
                connection.executemany(
                    "INSERT OR IGNORE INTO entry_locations (lookup_kind, lookup_value, byte_offset, source_order) VALUES (?, ?, ?, ?)", batch
                )
            connection.execute("INSERT INTO metadata VALUES ('source_signature', ?)", (signature,))
        temporary_path.replace(locator_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    if progress:
        progress("Kaikki entry locator: complete")
    return True


def _entry_locations(locator_path: Path, lemmas: set[str]) -> tuple[list[tuple[int, int]], set[str]]:
    locations: set[tuple[int, int]] = set()
    unresolved: set[str] = set()
    with open_connection(locator_path) as connection:
        for lemma in lemmas:
            rows = connection.execute(
                "SELECT byte_offset, source_order FROM entry_locations WHERE (lookup_kind = 'word' AND lookup_value = ?) OR (lookup_kind = 'template' AND lookup_value = ?) ORDER BY source_order",
                (lemma, f"{PRONOUN_TEMPLATE_PREFIX}{lemma}"),
            ).fetchall()
            if rows:
                locations.update(rows)
            else:
                unresolved.add(lemma)
    return sorted(locations, key=lambda item: item[1]), unresolved


def _entry_pattern(lemmas: set[str]) -> re.Pattern[str] | None:
    if not lemmas:
        return None
    encodings = {json.dumps(lemma, ensure_ascii=ensure_ascii) for lemma in lemmas for ensure_ascii in (False, True)}
    word_pattern = r'"word"\s*:\s*(?:' + "|".join(re.escape(encoded) for encoded in encodings) + r')'
    form_pattern = r'"form"\s*:\s*(?:' + "|".join(re.escape(encoded) for encoded in encodings) + r')'
    template_encodings = {
        json.dumps(f"{PRONOUN_TEMPLATE_PREFIX}{lemma}", ensure_ascii=ensure_ascii)
        for lemma in lemmas for ensure_ascii in (False, True)
    }
    template_pattern = r'"name"\s*:\s*(?:' + "|".join(re.escape(encoded) for encoded in template_encodings) + r')'
    return re.compile(f"(?:{word_pattern}|{form_pattern}|{template_pattern})")


def _index_entry(
    connection: sqlite3.Connection, entry: dict[str, object], lemmas: set[str], imperative_lemmas: set[str], source_order: int,
    batch: list[tuple[str, str, str, str, int]], pronoun_numbers: dict[str, set[str]],
) -> None:
    if entry.get("lang_code") != "fi" or not isinstance(entry.get("word"), str):
        return
    entry_pos = entry.get("pos")
    allow_plural_partitive = entry_pos in PLURAL_NOMINAL_POS
    allow_plural_genitive = entry_pos in PLURAL_NOMINAL_POS
    allow_ordinary_plural_locals = entry_pos in PLURAL_NOMINAL_POS
    allow_adjective_comparison = entry_pos == "adj"
    entry_lemmas = _owned_lemmas(entry, lemmas)
    pronoun_owners = _pronoun_owners(entry, lemmas) if _is_pronoun_entry(entry) else {}
    for lemma, number in pronoun_owners.items():
        pronoun_numbers.setdefault(lemma, set()).add(number)
    if not entry_lemmas and not pronoun_owners:
        return
    for raw_form in entry.get("forms", []):
        if not isinstance(raw_form, dict):
            continue
        raw_tags = raw_form.get("tags", [])
        tags = {tag for tag in raw_tags if isinstance(tag, str)} if isinstance(raw_tags, list) else set()
        if (
            raw_form.get("source") == "conjugation"
            and {"imperative", "second-person"}.issubset(tags)
            and tags.intersection({"singular", "plural"})
            and "negative" not in tags
        ):
            for lemma in entry_lemmas.intersection(imperative_lemmas):
                surface = raw_form.get("form")
                if isinstance(surface, str) and surface and " " not in surface:
                    connection.execute("INSERT OR IGNORE INTO imperative_surfaces (lemma, surface) VALUES (?, ?)", (lemma, surface.casefold()))
        if raw_form.get("source") in {"declension", "inflection"} and "possessive" in tags and not tags.intersection({"rare", "archaic", "obsolete"}):
            surface = raw_form.get("form")
            if isinstance(surface, str) and surface and " " not in surface and surface != "-":
                for lemma in entry_lemmas:
                    connection.execute("INSERT OR IGNORE INTO possessive_surfaces (lemma, surface) VALUES (?, ?)", (lemma, surface.casefold()))
        if raw_form.get("source") == "conjugation" and "negative" in tags:
            category = (
                "negative-conditional" if "conditional" in tags and not tags.intersection({"past", "perfect", "pluperfect", "passive", "imperative", "potential"})
                else "negative-passive" if {"passive", "present"}.issubset(tags) and not tags.intersection({"past", "perfect", "pluperfect", "imperative", "potential"})
                else "negative-imperative" if {"imperative", "second-person"}.issubset(tags) and tags.intersection({"singular", "plural"})
                else None
            )
            surface = raw_form.get("form")
            if category and isinstance(surface, str) and surface and surface != "-" and " " in surface:
                for lemma in entry_lemmas:
                    connection.execute(
                        "INSERT OR IGNORE INTO negative_context_surfaces (lemma, category, surface) VALUES (?, ?, ?)",
                        (lemma, category, surface.casefold()),
                    )
        for lemma, number in pronoun_owners.items():
            if number not in tags:
                continue
            for profile, slot, _ in _slots_for(
                raw_form,
                plural_nominal=number == "plural",
                allow_personal_pronoun_accusative=lemma in PERSONAL_PRONOUNS,
                allow_plural_partitive=allow_plural_partitive,
                allow_plural_genitive=allow_plural_genitive,
                allow_ordinary_plural_locals=allow_ordinary_plural_locals,
                allow_adjective_comparison=allow_adjective_comparison,
            ):
                batch.append((lemma, profile, slot, raw_form["form"], source_order))
        if pronoun_owners:
            continue
        for lemma in entry_lemmas:
            for profile, slot, _ in _slots_for(
                raw_form,
                allow_personal_pronoun_accusative=lemma in PERSONAL_PRONOUNS,
                allow_plural_partitive=allow_plural_partitive,
                allow_plural_genitive=allow_plural_genitive,
                allow_ordinary_plural_locals=allow_ordinary_plural_locals,
                allow_adjective_comparison=allow_adjective_comparison,
            ):
                batch.append((lemma, profile, slot, raw_form["form"], source_order))


def _populate_index(
    connection: sqlite3.Connection, source_path: Path, locator_path: Path, lemmas: set[str], imperative_lemmas: set[str],
    progress: Callable[[str], None] | None, *, show_fallback_progress: bool = False,
) -> None:
    locations, fallback_lemmas = _entry_locations(locator_path, lemmas)
    batch: list[tuple[str, str, str, str, int]] = []
    pronoun_numbers: dict[str, set[str]] = {}

    def index_entry(entry: dict[str, object], source_order: int) -> None:
        _index_entry(connection, entry, lemmas, imperative_lemmas, source_order, batch, pronoun_numbers)
        if len(batch) >= 10_000:
            connection.executemany("INSERT INTO candidates (lemma, profile, slot, form, source_order) VALUES (?, ?, ?, ?, ?)", batch)
            batch.clear()

    with source_path.open("rb") as source:
        for offset, source_order in locations:
            source.seek(offset)
            try:
                entry = json.loads(source.readline())
            except json.JSONDecodeError:
                continue
            if isinstance(entry, dict):
                index_entry(entry, source_order)

    pattern = _entry_pattern(fallback_lemmas)
    if pattern is not None:
        if progress:
            progress("Kaikki form index: scanning unresolved entries")
        total_bytes = source_path.stat().st_size
        next_percent = 10
        with source_path.open(encoding="utf-8") as source:
            processed_bytes = 0
            for source_order, line in enumerate(source):
                processed_bytes += len(line.encode("utf-8"))
                if show_fallback_progress:
                    next_percent = _report_scan_progress(progress, "Kaikki form index", processed_bytes, total_bytes, next_percent)
                if not pattern.search(line):
                    continue
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(entry, dict):
                    index_entry(entry, source_order)
    if batch:
        connection.executemany("INSERT INTO candidates (lemma, profile, slot, form, source_order) VALUES (?, ?, ?, ?, ?)", batch)
    for lemma, numbers in pronoun_numbers.items():
        if "plural" in numbers:
            connection.execute("DELETE FROM candidates WHERE lemma = ? AND profile = 'nominal'", (lemma,))
        if "singular" in numbers:
            connection.execute("DELETE FROM candidates WHERE lemma = ? AND profile = 'nominal' AND slot = 'nominative-plural'", (lemma,))


def ensure_index(
    source_path: Path, index_path: Path, words: set[str], *, imperative_lemmas: set[str] | None = None,
    progress: Callable[[str], None] | None = None, locator_path: Path | None = None,
) -> KaikkiIndexUpdate:
    """Keep a Kaikki subset cache current without rescanning known source entries."""
    locator_path = locator_path or index_path.with_name("kaikki-locations.sqlite")
    lemmas = {word.casefold() for word in words}
    imperative_lemmas = {lemma.casefold() for lemma in imperative_lemmas or set()}
    locator_rebuilt = _ensure_entry_locator(source_path, locator_path, progress)
    signature = _source_signature(source_path, INDEX_VERSION)
    existing_requests: dict[str, bool] = {}
    cache_is_current = index_path.exists() and _metadata_value(index_path, "source_signature") == signature
    if cache_is_current:
        try:
            with open_connection(index_path) as connection:
                existing_requests = {lemma: bool(imperative) for lemma, imperative in connection.execute("SELECT lemma, imperative_requested FROM indexed_requests")}
        except sqlite3.DatabaseError:
            cache_is_current = False
    if not cache_is_current:
        if progress:
            progress("Kaikki form index: rebuilding")
        temporary_path = index_path.with_suffix(".tmp")
        temporary_path.unlink(missing_ok=True)
        try:
            with open_connection(temporary_path) as connection:
                connection.execute("PRAGMA journal_mode = OFF")
                connection.executescript(INDEX_SCHEMA)
                _populate_index(connection, source_path, locator_path, lemmas, imperative_lemmas, progress)
                connection.executemany(
                    "INSERT INTO indexed_requests (lemma, imperative_requested) VALUES (?, ?)",
                    ((lemma, int(lemma in imperative_lemmas)) for lemma in lemmas),
                )
                connection.execute("INSERT INTO metadata VALUES ('source_signature', ?)", (signature,))
            temporary_path.replace(index_path)
        finally:
            temporary_path.unlink(missing_ok=True)
        if progress:
            progress("Kaikki form index: complete")
        return KaikkiIndexUpdate(True, locator_rebuilt)

    requested_updates = {
        lemma for lemma in lemmas
        if lemma not in existing_requests or (lemma in imperative_lemmas and not existing_requests[lemma])
    }
    if not requested_updates:
        if progress:
            progress("Kaikki form index: reusing existing index")
        return KaikkiIndexUpdate(False, locator_rebuilt)

    if progress:
        progress(f"Kaikki form index: adding {len(requested_updates):,} requested entries")
    with open_connection(index_path) as connection:
        for lemma in requested_updates.intersection(existing_requests):
            connection.execute("DELETE FROM candidates WHERE lemma = ?", (lemma,))
            connection.execute("DELETE FROM imperative_surfaces WHERE lemma = ?", (lemma,))
            connection.execute("DELETE FROM possessive_surfaces WHERE lemma = ?", (lemma,))
            connection.execute("DELETE FROM negative_context_surfaces WHERE lemma = ?", (lemma,))
        _populate_index(connection, source_path, locator_path, requested_updates, imperative_lemmas.intersection(requested_updates), progress)
        connection.executemany(
            "INSERT OR REPLACE INTO indexed_requests (lemma, imperative_requested) VALUES (?, ?)",
            ((lemma, int(lemma in imperative_lemmas)) for lemma in requested_updates),
        )
    if progress:
        progress("Kaikki form index: complete")
    return KaikkiIndexUpdate(True, locator_rebuilt)


def generated_forms(index_path: Path, word: str) -> tuple[list[GeneratedForm], dict[str, list[str]]]:
    forms: list[GeneratedForm] = []
    alternatives: dict[str, list[str]] = {}
    labels = {("nominal", slot): label for slot, label, _ in NOMINAL_SLOTS}
    labels[("nominal", PLURAL_PARTITIVE_SLOT[0])] = PLURAL_PARTITIVE_SLOT[1]
    labels[("nominal", PLURAL_GENITIVE_SLOT[0])] = PLURAL_GENITIVE_SLOT[1]
    labels.update({("nominal", slot): label for slot, label, _ in ORDINARY_PLURAL_LOCAL_SLOTS})
    labels.update({("nominal-plural", slot): label for slot, label, _ in NOMINAL_PLURAL_SLOTS})
    labels.update({(profile, PERSONAL_PRONOUN_ACCUSATIVE_SLOT[0]): PERSONAL_PRONOUN_ACCUSATIVE_SLOT[1] for profile in ("nominal", "nominal-plural")})
    labels.update({("verb", slot): label for slot, label, _ in VERB_SLOTS})
    labels.update({("verb", slot): label for slot, label, _ in NEGATIVE_PRESENT_VERB_SLOTS})
    labels.update({("verb", slot): label for slot, label, _ in NEGATIVE_PAST_VERB_SLOTS})
    labels[("verb", PRESENT_PASSIVE_SLOT[0])] = PRESENT_PASSIVE_SLOT[1]
    labels.update({("adjective-comparison", slot): label for slot, label, _ in ADJECTIVE_COMPARISON_SLOTS})
    with open_connection(index_path) as connection:
        rows = connection.execute(
            """SELECT profile, slot, form FROM candidates WHERE lemma = ?
               ORDER BY profile, slot, source_order""",
            (word.casefold(),),
        ).fetchall()
    grouped: dict[tuple[str, str], list[str]] = {}
    for profile, slot, form in rows:
        grouped.setdefault((profile, slot), []).append(form)
    for (profile, slot), candidates in sorted(grouped.items()):
        unique = list(dict.fromkeys(candidates))
        if not unique:
            continue
        card_key = f"adjective:{slot}" if profile == "adjective-comparison" else f"{profile}:{slot}"
        forms.append(GeneratedForm(card_key, unique[0], profile, labels[(profile, slot)]))
        if len(unique) > 1:
            alternatives[card_key] = unique[1:]
    return forms, alternatives


def government_verb_surfaces(index_path: Path, lemmas: set[str]) -> dict[str, set[str]]:
    """Return indexed conjugated surfaces for a small, explicitly curated verb registry."""
    result = {lemma.casefold(): set() for lemma in lemmas}
    if not result or not index_path.exists():
        return result
    with open_connection(index_path) as connection:
        for lemma, form in connection.execute("SELECT lemma, form FROM candidates WHERE lemma IN (%s)" % ",".join("?" for _ in result), tuple(result)):
            result[lemma].add(form.casefold())
    return result


def imperative_verb_surfaces(index_path: Path, lemmas: set[str]) -> dict[str, set[str]]:
    result = {lemma.casefold(): set() for lemma in lemmas}
    if not result or not index_path.exists(): return result
    with open_connection(index_path) as connection:
        for lemma, surface in connection.execute("SELECT lemma, surface FROM imperative_surfaces WHERE lemma IN (%s)" % ",".join("?" for _ in result), tuple(result)):
            result[lemma].add(surface)
    return result


def possessive_form_surfaces(index_path: Path, lemmas: set[str]) -> dict[str, set[str]]:
    result = {lemma.casefold(): set() for lemma in lemmas}
    if not result or not index_path.exists():
        return result
    with open_connection(index_path) as connection:
        for lemma, surface in connection.execute("SELECT lemma, surface FROM possessive_surfaces WHERE lemma IN (%s)" % ",".join("?" for _ in result), tuple(result)):
            result[lemma].add(surface)
    return result


def negative_context_surfaces(index_path: Path, lemmas: set[str]) -> dict[str, set[str]]:
    """Return verified multi-word negative constructions grouped by teaching context."""
    result: dict[str, set[str]] = {}
    if not lemmas or not index_path.exists():
        return result
    with open_connection(index_path) as connection:
        placeholders = ",".join("?" for _ in lemmas)
        for category, surface in connection.execute(
            f"SELECT DISTINCT category, surface FROM negative_context_surfaces WHERE lemma IN ({placeholders})",
            tuple(lemma.casefold() for lemma in lemmas),
        ):
            result.setdefault(category, set()).add(surface)
    return result


RECOMMENDATION_INDEX_SCHEMA = """
CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE surface_lemmas (surface TEXT NOT NULL, lemma TEXT NOT NULL, PRIMARY KEY (surface, lemma));
CREATE INDEX idx_surface_lemmas_surface ON surface_lemmas(surface);
"""


def _recommendation_signature(path: Path, surfaces: set[str]) -> str:
    stat = path.stat()
    encoded = "\0".join(sorted(surfaces)).encode("utf-8")
    return f"{RECOMMENDATION_INDEX_VERSION}:{stat.st_size}:{stat.st_mtime_ns}:{hashlib.sha256(encoded).hexdigest()}"


def ensure_recommendation_index(source_path: Path, index_path: Path, surfaces: set[str], *, progress: Callable[[str], None] | None = None) -> bool:
    """Build a small reverse morphology cache for recommendation candidates."""
    signature = _recommendation_signature(source_path, surfaces)
    if index_path.exists():
        with open_connection(index_path) as connection:
            row = connection.execute("SELECT value FROM metadata WHERE key = 'source_signature'").fetchone()
        if row and row[0] == signature:
            if progress:
                progress("Recommendation lemma index: reusing existing index")
            return False

    if progress:
        progress("Recommendation lemma index: rebuilding")
    temporary_path = index_path.with_suffix(".tmp")
    temporary_path.unlink(missing_ok=True)
    try:
        with open_connection(temporary_path) as connection:
            connection.executescript(RECOMMENDATION_INDEX_SCHEMA)
            encodings = {json.dumps(surface, ensure_ascii=ensure_ascii) for surface in surfaces for ensure_ascii in (False, True)}
            surface_pattern = r'(?:"form"|"word")\s*:\s*(?:' + "|".join(re.escape(encoded) for encoded in encodings) + r')'
            pattern = re.compile(surface_pattern) if encodings else None
            batch: list[tuple[str, str]] = []
            with source_path.open(encoding="utf-8") as source:
                processed_bytes = 0
                next_percent = 10
                total_bytes = source_path.stat().st_size
                for line in source:
                    processed_bytes += len(line.encode("utf-8"))
                    next_percent = _report_scan_progress(progress, "Recommendation lemma index", processed_bytes, total_bytes, next_percent)
                    if pattern is None or not pattern.search(line):
                        continue
                    try:
                        entry = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    lemma = entry.get("word")
                    if entry.get("lang_code") != "fi" or not isinstance(lemma, str) or " " in lemma:
                        continue
                    senses = entry.get("senses", [])
                    if lemma.casefold() in surfaces and isinstance(senses, list) and any(
                        isinstance(sense, dict) and not sense.get("form_of") for sense in senses
                    ):
                        batch.append((lemma.casefold(), lemma.casefold()))
                    for raw_form in entry.get("forms", []):
                        if not isinstance(raw_form, dict):
                            continue
                        surface = raw_form.get("form")
                        source_name = raw_form.get("source")
                        raw_tags = raw_form.get("tags", [])
                        if not isinstance(surface, str) or not isinstance(source_name, str) or not isinstance(raw_tags, list):
                            continue
                        tags = {tag for tag in raw_tags if isinstance(tag, str)}
                        if surface.casefold() not in surfaces or not _is_normalizable_form(source_name, tags):
                            continue
                        if not surface or surface == "-" or " " in surface or tags.intersection(DISALLOWED_TAGS):
                            continue
                        batch.append((surface.casefold(), lemma.casefold()))
            if batch:
                connection.executemany("INSERT OR IGNORE INTO surface_lemmas (surface, lemma) VALUES (?, ?)", batch)
            connection.execute("INSERT INTO metadata VALUES ('source_signature', ?)", (signature,))
        temporary_path.replace(index_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    if progress:
        progress("Recommendation lemma index: complete")
    return True


def recommendation_lemmas(index_path: Path) -> dict[str, str]:
    """Return only unambiguous surface-to-lemma mappings from the cache."""
    if not index_path.exists():
        return {}
    with open_connection(index_path) as connection:
        rows = connection.execute(
            "SELECT surface, GROUP_CONCAT(lemma), COUNT(*) FROM surface_lemmas GROUP BY surface HAVING COUNT(*) = 1"
        ).fetchall()
    return {surface: lemma for surface, lemma, _ in rows}
