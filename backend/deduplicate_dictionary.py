from __future__ import annotations

import argparse
import shutil
from dataclasses import dataclass
from pathlib import Path

from backend.app.config import PROJECT_ROOT


@dataclass(frozen=True)
class DeduplicationResult:
    content: str
    duplicate_headwords: int
    removed_lines: int
    merged_meanings: int


def deduplicate_dictionary(content: str, *, source: str = "dictionary.txt") -> DeduplicationResult:
    """Consolidate repeated dictionary headwords without discarding meanings."""
    output: list[str] = []
    entries: dict[str, tuple[int, list[str]]] = {}
    duplicate_headwords: set[str] = set()
    removed_lines = 0
    merged_meanings = 0

    for number, line in enumerate(content.splitlines(), start=1):
        if not line.strip() or line.startswith("#"):
            output.append(line)
            continue
        if line.count(" - ") != 1:
            raise ValueError(f"{source}: line {number}: expected exactly one ' - ' separator")
        word, meanings_text = line.split(" - ", 1)
        word = word.strip()
        meanings = [meaning.strip() for meaning in meanings_text.split(" / ")]
        if not word or not meanings_text.strip() or any(not meaning for meaning in meanings):
            raise ValueError(f"{source}: line {number}: empty field")

        existing = entries.get(word)
        if existing is None:
            entry_index = len(output)
            entries[word] = (entry_index, meanings)
            output.append(f"{word} - {' / '.join(meanings)}")
            continue

        duplicate_headwords.add(word)
        removed_lines += 1
        entry_index, merged = existing
        for meaning in meanings:
            if meaning not in merged:
                merged.append(meaning)
                merged_meanings += 1
        output[entry_index] = f"{word} - {' / '.join(merged)}"

    return DeduplicationResult(
        "\n".join(output) + "\n",
        len(duplicate_headwords),
        removed_lines,
        merged_meanings,
    )


def deduplicate_file(dictionary_path: Path, backup_path: Path, *, apply: bool) -> DeduplicationResult:
    original = dictionary_path.read_text(encoding="utf-8")
    result = deduplicate_dictionary(original, source=str(dictionary_path))
    if apply and result.removed_lines:
        backup_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(dictionary_path, backup_path)
        dictionary_path.write_text(result.content, encoding="utf-8")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Consolidate duplicate dictionary headwords")
    parser.add_argument("--apply", action="store_true", help="back up and rewrite dictionary.txt")
    parser.add_argument(
        "--backup",
        type=Path,
        default=PROJECT_ROOT / "data" / "dictionary-before-deduplication.txt",
        help="backup path used with --apply",
    )
    arguments = parser.parse_args()
    dictionary_path = PROJECT_ROOT / "dictionary.txt"
    result = deduplicate_file(dictionary_path, arguments.backup, apply=arguments.apply)
    action = "Rewrote" if arguments.apply and result.removed_lines else "Checked"
    print(
        f"{action} {dictionary_path.relative_to(PROJECT_ROOT)}: "
        f"{result.duplicate_headwords} duplicate headwords, "
        f"{result.removed_lines} duplicate lines removed, "
        f"{result.merged_meanings} meanings merged."
    )
    if arguments.apply and result.removed_lines:
        print(f"Backup: {arguments.backup.relative_to(PROJECT_ROOT)}")


if __name__ == "__main__":
    main()
