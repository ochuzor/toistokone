"""Convert aligned OPUS TildeMODEL Finnish-English files into sentence input."""
from __future__ import annotations

import argparse
import os
import tempfile
from itertools import zip_longest
from pathlib import Path
from typing import Callable

from backend.app.config import PROJECT_ROOT


def _escape_import_delimiter(value: str) -> tuple[str, int]:
    replacements = 0
    while " - " in value:
        replacements += value.count(" - ")
        value = value.replace(" - ", " — ")
    return value, replacements


def extract_tildemodel(
    finnish_path: Path, english_path: Path, output_path: Path, *, progress: Callable[[str], None] | None = None,
) -> tuple[int, int]:
    """Write aligned pairs in ToistoKone's ``Finnish - English`` source format.

    The import format reserves a spaced hyphen as its field delimiter, so the
    same sequence inside source text is rendered as an em dash instead.
    """
    output_path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f"{output_path.stem}-", suffix=".tmp", dir=output_path.parent)
    os.close(descriptor)
    pair_count = 0
    normalized_delimiters = 0
    try:
        with finnish_path.open(encoding="utf-8") as finnish, english_path.open(encoding="utf-8") as english, Path(temporary_name).open("w", encoding="utf-8") as output:
            for line_number, (finnish_line, english_line) in enumerate(zip_longest(finnish, english), start=1):
                if finnish_line is None or english_line is None:
                    raise ValueError(f"aligned files differ in length at line {line_number}")
                source = finnish_line.rstrip("\r\n")
                translation = english_line.rstrip("\r\n")
                if not source or not translation:
                    raise ValueError(f"aligned files contain an empty sentence at line {line_number}")
                source, source_normalized = _escape_import_delimiter(source)
                translation, translation_normalized = _escape_import_delimiter(translation)
                normalized_delimiters += source_normalized + translation_normalized
                output.write(f"{source} - {translation}\n")
                pair_count += 1
                if progress and pair_count % 100_000 == 0:
                    progress(f"Converted {pair_count:,} aligned sentence pairs")
        Path(temporary_name).replace(output_path)
    finally:
        Path(temporary_name).unlink(missing_ok=True)
    return pair_count, normalized_delimiters


def main() -> None:
    parser = argparse.ArgumentParser(description="Convert OPUS TildeMODEL aligned files into ToistoKone sentence input")
    parser.add_argument("--finnish", type=Path, default=PROJECT_ROOT / "TildeMODEL" / "TildeMODEL.en-fi.fi")
    parser.add_argument("--english", type=Path, default=PROJECT_ROOT / "TildeMODEL" / "TildeMODEL.en-fi.en")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "sentences" / "tildemodel.txt")
    arguments = parser.parse_args()
    pairs, normalized = extract_tildemodel(arguments.finnish, arguments.english, arguments.output, progress=print)
    print(f"Wrote {pairs:,} sentence pairs to {arguments.output} ({normalized:,} internal delimiters normalized).")


if __name__ == "__main__":
    main()
