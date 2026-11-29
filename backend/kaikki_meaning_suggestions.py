from __future__ import annotations

import argparse
import json
import re
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from backend.app.config import PROJECT_ROOT


EXCLUDED_TAGS = {"archaic", "obsolete", "rare"}
MAX_GLOSSES = 3
ProgressReporter = Callable[[str], None]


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


def generate_suggestions(frequency_path: Path, dictionary_path: Path, kaikki_path: Path, limit: int = 500, progress: ProgressReporter | None = None) -> list[MeaningSuggestion]:
    if limit <= 0:
        raise ValueError("limit must be positive")
    if progress: progress("Reading frequency list")
    frequency = _frequency_words(frequency_path)
    ranks = {word: rank for rank, word in enumerate(frequency, start=1)}
    if progress: progress("Reading dictionary")
    known = _dictionary_words(dictionary_path)
    candidates = set(frequency).difference(known)
    surfaces: dict[str, set[str]] = {}
    glosses_by_lemma: dict[str, tuple[str, ...]] = {}
    if progress: progress("Reading Kaikki meanings")
    total_bytes = kaikki_path.stat().st_size
    processed_bytes = 0
    next_percent = 10
    with kaikki_path.open(encoding="utf-8") as source:
        for line in source:
            processed_bytes += len(line.encode("utf-8"))
            while progress and total_bytes and processed_bytes * 100 // total_bytes >= next_percent and next_percent < 100:
                progress(f"Reading Kaikki meanings: {next_percent}%")
                next_percent += 10
            try:
                entry = json.loads(line)
            except json.JSONDecodeError:
                continue
            if entry.get("lang_code") != "fi":
                continue
            word = entry.get("word")
            if not isinstance(word, str) or " " in word:
                continue
            lemma = word.casefold()
            glosses = _usable_glosses(entry)
            if not glosses:
                continue
            glosses_by_lemma.setdefault(lemma, glosses)
            if lemma in candidates:
                surfaces.setdefault(lemma, set()).add(lemma)
            for form in entry.get("forms", []):
                if not isinstance(form, dict):
                    continue
                surface = form.get("form")
                source_name = form.get("source")
                tags = {tag for tag in form.get("tags", []) if isinstance(tag, str)}
                if not isinstance(surface, str) or surface.casefold() not in candidates or source_name not in {"conjugation", "declension", "inflection"} or tags.intersection({"rare", "archaic", "obsolete"}):
                    continue
                surfaces.setdefault(surface.casefold(), set()).add(lemma)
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
    if progress: progress("Kaikki meaning scan: complete")
    return list(suggestions.values())


def render_suggestions(suggestions: list[MeaningSuggestion], limit: int) -> str:
    lines = ["# Kaikki meaning suggestions", "", f"Generated review list: up to {limit} dictionary-missing Finnish lemmas, ordered by frequency.", "", "Review each entry before manually adding it to `dictionary.txt`.", ""]
    lines.extend(f"- {item.lemma} — {' / '.join(item.glosses)} _(frequency rank #{item.rank})_" for item in suggestions)
    return "\n".join(lines) + "\n"


def render_dictionary_lines(suggestions: list[MeaningSuggestion]) -> str:
    """Render review-approved candidates in the existing dictionary input format."""
    return "\n".join(f"{item.lemma} - {' / '.join(item.glosses)}" for item in suggestions) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate reviewable Kaikki meaning suggestions")
    parser.add_argument("--limit", type=int, default=500, help="number of eligible suggestions to generate (default: 500)")
    arguments = parser.parse_args()
    root = PROJECT_ROOT
    suggestions = generate_suggestions(root / "frequency" / "fi_50k.txt", root / "dictionary.txt", root / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl", arguments.limit, progress=lambda message: print(message, flush=True))
    output = root / "data" / "kaikki-meaning-suggestions.md"
    dictionary_output = root / "data" / "kaikki-meaning-suggestions.txt"
    output.parent.mkdir(parents=True, exist_ok=True)
    print("Writing review files", flush=True)
    output.write_text(render_suggestions(suggestions, arguments.limit), encoding="utf-8")
    dictionary_output.write_text(render_dictionary_lines(suggestions), encoding="utf-8")
    print(f"Wrote {len(suggestions)} suggestions to {output.relative_to(root)} and {dictionary_output.relative_to(root)}.")


if __name__ == "__main__":
    main()
