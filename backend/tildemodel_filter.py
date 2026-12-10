"""Extract ordinary, frequency-accessible sentence pairs from TildeMODEL."""
from __future__ import annotations

import argparse
import os
import re
import tempfile
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from backend.app.config import PROJECT_ROOT
from backend.app.sentences import TOKEN_PATTERN
from backend.tatoeba_extract import load_frequency_ranks


DEFAULT_MAX_TOKENS = 12
DEFAULT_TOP_RANK = 5_000
ProgressReporter = Callable[[str], None]
STRUCTURAL_CHARACTERS = re.compile(r"[\[\]{}<>§|=+]")
UPPERCASE_ABBREVIATION = re.compile(r"^[A-ZÄÖÅ]{2,}$")


@dataclass
class TildeModelFilterReport:
    source_line_count: int = 0
    accepted_pair_count: int = 0
    rejected_length_count: int = 0
    rejected_frequency_count: int = 0
    rejected_structure_count: int = 0
    duplicate_sentence_count: int = 0
    duplicate_translation_count: int = 0
    output_sentence_count: int = 0
    output_translation_count: int = 0

    def render(self, *, max_tokens: int, top_rank: int) -> str:
        return "\n".join(
            [
                "# TildeMODEL sentence filter report",
                "",
                f"- Maximum Finnish word tokens: {max_tokens}",
                f"- Common-word rank limit: {top_rank:,}",
                f"- Source pairs: {self.source_line_count:,}",
                f"- Accepted pairs: {self.accepted_pair_count:,}",
                f"- Rejected for length: {self.rejected_length_count:,}",
                f"- Rejected for frequency: {self.rejected_frequency_count:,}",
                f"- Rejected for structure or metadata: {self.rejected_structure_count:,}",
                f"- Duplicate Finnish sentences consolidated: {self.duplicate_sentence_count:,}",
                f"- Duplicate translations consolidated: {self.duplicate_translation_count:,}",
                f"- Output Finnish sentences: {self.output_sentence_count:,}",
                f"- Output English translations: {self.output_translation_count:,}",
                "",
            ]
        )


def _is_ordinary_sentence(finnish: str) -> bool:
    if not finnish[:1].isupper() or not finnish.endswith((".", "!", "?")):
        return False
    if any(character.isdigit() for character in finnish) or STRUCTURAL_CHARACTERS.search(finnish):
        return False
    if ":" in finnish or ";" in finnish or "(" in finnish or ")" in finnish:
        return False
    return not any(UPPERCASE_ABBREVIATION.fullmatch(token) for token in TOKEN_PATTERN.findall(finnish))


def filter_tildemodel(
    frequency_path: Path,
    source_path: Path,
    *,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    top_rank: int = DEFAULT_TOP_RANK,
    progress: ProgressReporter | None = None,
) -> tuple[OrderedDict[str, list[str]], TildeModelFilterReport]:
    if max_tokens < 1 or top_rank < 1:
        raise ValueError("max_tokens and top_rank must be positive")
    ranks = load_frequency_ranks(frequency_path)
    report = TildeModelFilterReport()
    sentences: OrderedDict[str, list[str]] = OrderedDict()
    with source_path.open(encoding="utf-8") as source:
        for line in source:
            report.source_line_count += 1
            if progress and report.source_line_count % 100_000 == 0:
                progress(f"Read {report.source_line_count:,} TildeMODEL pairs; accepted {len(sentences):,} unique sentences")
            finnish, english = (value.strip() for value in line.rstrip("\n").split(" - ", 1))
            if not _is_ordinary_sentence(finnish):
                report.rejected_structure_count += 1
                continue
            tokens = TOKEN_PATTERN.findall(finnish.casefold())
            if len(tokens) < 3 or len(tokens) > max_tokens:
                report.rejected_length_count += 1
                continue
            if any(ranks.get(token, top_rank + 1) > top_rank for token in tokens):
                report.rejected_frequency_count += 1
                continue
            report.accepted_pair_count += 1
            if finnish in sentences:
                report.duplicate_sentence_count += 1
            else:
                sentences[finnish] = []
            if english in sentences[finnish]:
                report.duplicate_translation_count += 1
            else:
                sentences[finnish].append(english)
    report.output_sentence_count = len(sentences)
    report.output_translation_count = sum(len(translations) for translations in sentences.values())
    return sentences, report


def _render_sentences(sentences: OrderedDict[str, list[str]]) -> str:
    return "".join(f"{finnish} - {' / '.join(translations)}\n" for finnish, translations in sentences.items())


def _write_new_file(path: Path, contents: str, *, force: bool) -> None:
    if path.exists() and not force:
        raise FileExistsError(f"refusing to overwrite existing file: {path}; use --force to replace it")
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent, text=True)
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as output:
            output.write(contents)
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)


def run_filter(
    frequency_path: Path,
    source_path: Path,
    output_path: Path,
    report_path: Path,
    *,
    max_tokens: int = DEFAULT_MAX_TOKENS,
    top_rank: int = DEFAULT_TOP_RANK,
    force: bool = False,
    progress: ProgressReporter | None = None,
) -> TildeModelFilterReport:
    if not force:
        existing = [path for path in (output_path, report_path) if path.exists()]
        if existing:
            raise FileExistsError(f"refusing to overwrite existing file(s): {', '.join(str(path) for path in existing)}; use --force to replace them")
    sentences, report = filter_tildemodel(
        frequency_path, source_path, max_tokens=max_tokens, top_rank=top_rank, progress=progress,
    )
    _write_new_file(output_path, _render_sentences(sentences), force=force)
    _write_new_file(
        report_path,
        report.render(max_tokens=max_tokens, top_rank=top_rank),
        force=force,
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Filter TildeMODEL into simple ToistoKone sentence pairs")
    parser.add_argument("--frequency-file", type=Path, default=PROJECT_ROOT / "frequency" / "fi_50k.txt")
    parser.add_argument("--sentences-file", type=Path, default=PROJECT_ROOT / "sentences" / "tildemodel.txt")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "sentences" / "tildemodel-simple.txt")
    parser.add_argument("--report", type=Path, default=PROJECT_ROOT / "reports" / "tildemodel-filter-report.md")
    parser.add_argument("--max-tokens", type=int, default=DEFAULT_MAX_TOKENS)
    parser.add_argument("--top-rank", type=int, default=DEFAULT_TOP_RANK)
    parser.add_argument("--force", action="store_true", help="replace existing output and report files")
    arguments = parser.parse_args()
    try:
        report = run_filter(
            arguments.frequency_file,
            arguments.sentences_file,
            arguments.output,
            arguments.report,
            max_tokens=arguments.max_tokens,
            top_rank=arguments.top_rank,
            force=arguments.force,
            progress=print,
        )
    except (FileExistsError, ValueError) as error:
        parser.error(str(error))
    print(report.render(max_tokens=arguments.max_tokens, top_rank=arguments.top_rank), end="")


if __name__ == "__main__":
    main()
