"""Generate an unlockable learning path from one Finnish reading text."""
from __future__ import annotations

import argparse
import re
import shutil
import tempfile
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

from backend.app.config import PROJECT_ROOT
from backend.app.sentences import tokens
from backend.kaikki_meaning_suggestions import (
    ManualReview, PassageWordResolution, WordListSuggestionReport,
    generate_word_list_suggestions,
)


@dataclass(frozen=True)
class SourceText:
    path: Path
    key: str
    source: str | None
    title: str
    body: str
    paragraphs: tuple[str, ...]
    resolutions: tuple[tuple[str, str], ...]


CONTENT_TOKEN_PATTERN = re.compile(r"\w+(?:[.-]\w+)*", re.UNICODE)
DOMAIN_PATTERN = re.compile(r"(?:[\w-]+\.)+[a-z]{2,}", re.IGNORECASE | re.UNICODE)


def _read_source(root: Path, source: Path) -> SourceText:
    source = source if source.is_absolute() else root / source
    reading_root = (root / "reading-texts").resolve()
    resolved = source.resolve()
    if not resolved.is_file() or resolved.suffix != ".md" or not resolved.is_relative_to(reading_root):
        raise ValueError(f"source must be a Markdown file inside {reading_root}")
    lines = resolved.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"{resolved}: expected opening '---' metadata")
    key: str | None = None
    source_name: str | None = None
    resolutions: OrderedDict[str, str] = OrderedDict()
    position = 1
    while position < len(lines) and lines[position].strip() != "---":
        line = lines[position].strip(); position += 1
        if line.startswith("id: ") and key is None:
            key = line[4:].strip()
        elif line.startswith("source: ") and source_name is None:
            source_name = line[8:].strip()
            if not source_name:
                raise ValueError(f"{resolved}: source must not be blank")
        elif line.startswith("resolve: "):
            mapping = line[9:].strip()
            if mapping.count(" -> ") != 1:
                raise ValueError(f"{resolved}: resolve metadata must use 'surface -> dictionary entry'")
            surface, lemma = (part.strip().casefold() for part in mapping.split(" -> ", 1))
            if not re.fullmatch(r"\w+", surface, re.UNICODE) or not lemma:
                raise ValueError(f"{resolved}: resolve metadata must name one source token and a dictionary entry")
            if surface in resolutions:
                raise ValueError(f"{resolved}: duplicate resolve metadata for '{surface}'")
            resolutions[surface] = lemma
        elif line:
            raise ValueError(f"{resolved}: expected id, optional source, or resolve metadata")
    if position == len(lines) or not key:
        raise ValueError(f"{resolved}: missing closing metadata or id")
    body_lines = lines[position + 1:]
    title: str | None = None
    body: list[str] = []
    paragraphs: list[str] = []
    current: list[str] = []
    for raw in body_lines:
        line = raw.strip()
        if title is None:
            if not line:
                continue
            if not line.startswith("# "):
                raise ValueError(f"{resolved}: expected '# Title'")
            title = line[2:].strip(); body.append(raw); continue
        body.append(raw)
        if not line or line.startswith("## "):
            if current:
                paragraphs.append(" ".join(current)); current = []
            continue
        current.append(line)
    if current:
        paragraphs.append(" ".join(current))
    if not title or not paragraphs:
        raise ValueError(f"{resolved}: requires a title and Finnish paragraphs")
    return SourceText(resolved.relative_to(root), key, source_name, title, "\n".join(body).strip() + "\n", tuple(paragraphs), tuple(resolutions.items()))


def _dictionary_entries(root: Path) -> dict[str, tuple[str, ...]]:
    entries: dict[str, tuple[str, ...]] = {}
    for number, raw_line in enumerate((root / "dictionary.txt").read_text(encoding="utf-8").splitlines(), start=1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.count(" - ") != 1:
            raise ValueError(f"dictionary.txt: line {number}: expected exactly one ' - ' separator")
        word, meanings = line.split(" - ", 1)
        entries[word.strip().casefold()] = tuple(item.strip() for item in meanings.split(" / ") if item.strip())
    return entries


def _reading_vocabulary(
    source: SourceText, dictionary: dict[str, tuple[str, ...]],
) -> tuple[tuple[PassageWordResolution, ...], tuple[str, ...], tuple[ManualReview, ...], tuple[ManualReview, ...]]:
    ignored: OrderedDict[str, str] = OrderedDict()
    token_sequence: list[str] = []
    for paragraph in source.paragraphs:
        for raw_token in CONTENT_TOKEN_PATTERN.findall(paragraph):
            normalized = raw_token.casefold()
            if raw_token.replace(".", "").isdigit():
                ignored.setdefault(raw_token, "numeric date or number")
            elif DOMAIN_PATTERN.fullmatch(raw_token):
                ignored.setdefault(raw_token, "web address or domain")
            elif "-" in raw_token and raw_token[0].isupper():
                ignored.setdefault(raw_token, "capitalized hyphenated proper-name compound")
            else:
                token_sequence.extend(part.casefold() for part in re.findall(r"\w+", raw_token, re.UNICODE) if not part.isdigit())

    phrase_candidates: dict[str, list[tuple[tuple[str, ...], str]]] = {}
    for entry, meanings in dictionary.items():
        phrase = tuple(re.findall(r"\w+", entry, re.UNICODE))
        if len(phrase) > 1:
            phrase_candidates.setdefault(phrase[0], []).append((phrase, entry))
    for candidates in phrase_candidates.values():
        candidates.sort(key=lambda item: len(item[0]), reverse=True)

    known: list[PassageWordResolution] = []
    unresolved: OrderedDict[str, None] = OrderedDict()
    invalid_overrides: list[ManualReview] = []
    overrides = dict(source.resolutions)
    for surface, lemma in overrides.items():
        if lemma not in dictionary:
            invalid_overrides.append(ManualReview(surface, f"resolve target '{lemma}' is not in dictionary.txt"))
    position = 0
    while position < len(token_sequence):
        token = token_sequence[position]
        match = next(((parts, entry) for parts, entry in phrase_candidates.get(token, []) if tuple(token_sequence[position:position + len(parts)]) == parts), None)
        if match is not None:
            parts, entry = match
            known.append(PassageWordResolution(" ".join(parts), entry, dictionary[entry], True))
            position += len(parts)
            continue
        if token in overrides and overrides[token] in dictionary:
            lemma = overrides[token]
            known.append(PassageWordResolution(token, lemma, dictionary[lemma], True))
        else:
            unresolved.setdefault(token, None)
        position += 1
    return tuple(known), tuple(unresolved), tuple(ManualReview(surface, reason) for surface, reason in ignored.items()), tuple(invalid_overrides)


def _difficulty(lemmas: tuple[str, ...], paragraphs: tuple[str, ...], root: Path) -> int:
    ranks = {line.split()[0].casefold(): number for number, line in enumerate((root / "frequency" / "fi_50k.txt").read_text(encoding="utf-8").splitlines(), 1) if len(line.split()) == 2}
    values = [ranks.get(lemma, 50_001) for lemma in lemmas]
    rare_share = sum(rank > 5_000 for rank in values) / max(1, len(values))
    longest = max((len(tokens(paragraph)) for paragraph in paragraphs), default=0)
    if rare_share > .30 or longest > 22 or any(rank > 15_000 for rank in values):
        return 3
    if rare_share > .10 or longest > 12 or any(rank > 3_000 for rank in values):
        return 2
    return 1


def _report(source: SourceText, resolutions: tuple[PassageWordResolution, ...], ignored: tuple[ManualReview, ...], reviews: tuple[ManualReview, ...]) -> str:
    known: OrderedDict[str, tuple[str, ...]] = OrderedDict()
    missing: OrderedDict[str, tuple[str, ...]] = OrderedDict()
    for item in resolutions:
        (known if item.known_lemma else missing).setdefault(item.lemma, item.glosses)
    lines = [f"# Source: {source.path}", "", "# Already in dictionary", ""]
    if known:
        lines.extend(f"{word} - {' / '.join(meanings)}" for word, meanings in known.items())
    else:
        lines.append("None")
    lines.extend(["", "# Suggested additions — review before copying", ""])
    if missing:
        lines.extend(f"{word} - {' / '.join(meanings)}" for word, meanings in missing.items())
    else:
        lines.append("None")
    if ignored:
        lines.extend(["", "# Ignored non-vocabulary content", ""])
        lines.extend(f"- {item.surface} — {item.reason}" for item in ignored)
    if reviews:
        lines.extend(["", "# Manual review needed", ""])
        lines.extend(f"- {item.surface} — {item.reason}" for item in reviews)
    return "\n".join(lines) + "\n"


def generate(root: Path, source_path: Path, chunk_size: int = 30) -> Path | None:
    if chunk_size < 10:
        raise ValueError("chunk size must be at least 10")
    source = _read_source(root, source_path)
    dictionary = _dictionary_entries(root)
    known, unresolved, ignored, invalid_overrides = _reading_vocabulary(source, dictionary)
    if unresolved:
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as word_list:
            word_list.write("\n".join(unresolved) + "\n")
            temporary_words = Path(word_list.name)
        try:
            suggestions: WordListSuggestionReport = generate_word_list_suggestions(root, temporary_words, progress=lambda message: print(message, flush=True))
        finally:
            temporary_words.unlink(missing_ok=True)
    else:
        suggestions = WordListSuggestionReport(source.path, (), ())
    resolutions = (*known, *suggestions.resolutions)
    reviews = (*invalid_overrides, *suggestions.manual_reviews)
    report_path = root / "reports" / f"reading-path-{source.key}.md"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(_report(source, resolutions, ignored, reviews), encoding="utf-8")
    if reviews or any(not item.known_lemma for item in resolutions):
        print(f"Review {report_path.relative_to(root)} and add missing dictionary entries before generating the path.")
        return None
    lemmas = tuple(OrderedDict((item.lemma, None) for item in resolutions))
    difficulty = _difficulty(lemmas, source.paragraphs, root)
    chunks = [list(lemmas[index:index + chunk_size]) for index in range(0, len(lemmas), chunk_size)]
    if len(chunks) > 1 and len(chunks[-1]) < 10:
        chunks[-2].extend(chunks.pop())
    path_key = f"reading-{source.key}"
    target_root = root / "generated-reading-content" / source.key
    staging = Path(tempfile.mkdtemp(prefix=f".{source.key}-", dir=target_root.parent if target_root.parent.exists() else root))
    try:
        sets_dir = staging / "learning-sets"; paths_dir = staging / "learning-paths"
        sets_dir.mkdir(parents=True); paths_dir.mkdir()
        set_keys: list[str] = []
        for ordinal, words in enumerate(chunks, 1):
            set_key = f"{path_key}-{ordinal:02d}"; set_keys.append(set_key)
            (sets_dir / f"{ordinal:02d}.md").write_text(
                f"---\nid: {set_key}\n---\n# {source.title} — Part {ordinal}\n\n" + "".join(f"- {word}\n" for word in words), encoding="utf-8"
            )
        (paths_dir / "path.md").write_text(
            f"---\nid: {path_key}\n---\n# {source.title}\n\n" + "".join(f"- {key}\n" for key in set_keys), encoding="utf-8"
        )
        (staging / "reading-text.md").write_text(
            f"---\nid: reading-{source.key}\nlearning-path: {path_key}\ndifficulty: {difficulty}\n" + (f"source: {source.source}\n" if source.source else "") + f"---\n\n{source.body}", encoding="utf-8"
        )
        target_root.parent.mkdir(parents=True, exist_ok=True)
        if target_root.exists():
            shutil.rmtree(target_root)
        staging.replace(target_root)
    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    print(f"Generated {len(lemmas)} base words in {len(chunks)} learning sets at difficulty {difficulty}.")
    print(f"Wrote {target_root.relative_to(root)} and review report {report_path.relative_to(root)}.")
    return target_root


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a learning path from a Finnish reading text")
    parser.add_argument("source", type=Path, help="Markdown source under reading-texts/")
    parser.add_argument("--chunk-size", type=int, default=30, help="base words per generated set (default: 30)")
    arguments = parser.parse_args()
    generate(PROJECT_ROOT, arguments.source, arguments.chunk_size)


if __name__ == "__main__":
    main()
