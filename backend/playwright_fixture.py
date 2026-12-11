"""Build disposable content and user data for browser verification."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path

from backend.app.auth import create_user, initialize as initialize_accounts
from backend.app.db import initialize_progress_database
from backend.pipeline import run_import
from backend.sqlite import open_connection


TEST_USERNAME = "playwright"
TEST_PASSWORD = "playwright-test-password"


@dataclass(frozen=True)
class FixturePaths:
    workspace: Path
    content_database: Path
    user_database: Path


def _noun_entry(word: str, stem: str) -> dict[str, object]:
    return {
        "word": word,
        "lang_code": "fi",
        "pos": "noun",
        "forms": [
            {"form": word, "source": "declension", "tags": ["nominative", "singular"]},
            {"form": f"{stem}n", "source": "declension", "tags": ["genitive", "singular"]},
            {"form": f"{stem}a", "source": "declension", "tags": ["partitive", "singular"]},
            {"form": f"{stem}t", "source": "declension", "tags": ["nominative", "plural"]},
        ],
    }


def _write_content_sources(workspace: Path) -> list[str]:
    (workspace / "sentences").mkdir(parents=True)
    (workspace / "frequency").mkdir()
    (workspace / "grammar-guides").mkdir()
    (workspace / "lexicon").mkdir()

    words = [
        ("talo", "talo", "house"),
        ("kirja", "kirj", "book"),
        ("auto", "auto", "car"),
        ("koira", "koir", "dog"),
        ("kukka", "kukk", "flower"),
        ("aamu", "aamu", "morning"),
        ("ilta", "ilt", "evening"),
        ("koulu", "koulu", "school"),
        ("ystävä", "ystäv", "friend"),
        ("kauppa", "kaupp", "shop"),
        ("ruoka", "ruok", "food"),
        ("vesi", "ves", "water"),
        ("perhe", "perh", "family"),
        ("lapsi", "laps", "child"),
        ("pöytä", "pöyd", "table"),
        ("ovi", "ov", "door"),
        ("huone", "huon", "room"),
        ("puisto", "puisto", "park"),
        ("päivä", "päiv", "day"),
        ("työ", "työ", "work"),
    ]
    (workspace / "dictionary.txt").write_text(
        "".join(f"{word} - {meaning}\n" for word, _stem, meaning in words), encoding="utf-8"
    )
    (workspace / "frequency" / "fi_50k.txt").write_text(
        "".join(f"{word} {index}\n" for index, (word, _stem, _meaning) in enumerate(words, start=1)),
        encoding="utf-8",
    )
    entries = [_noun_entry(word, stem) for word, stem, _meaning in words[:5]]
    (workspace / "lexicon" / "kaikki.org-dictionary-Finnish-words.jsonl").write_text(
        "".join(json.dumps(entry) + "\n" for entry in entries), encoding="utf-8"
    )
    (workspace / "sentences" / "practice.txt").write_text(
        "Talon ovi on auki. - The door of the house is open.\n"
        "Kirja on talossa. - The book is in the house.\n",
        encoding="utf-8",
    )
    graph_lines = ["talo - talossa / taloon", "talossa - talossani", "talon ovi - ovi"]
    graph_sources = {"talo", "talossa", "talon ovi"}
    for word, _stem, _meaning in words:
        for surface in (word, f"{_stem}n", f"{_stem}a", f"{_stem}t"):
            if surface not in graph_sources:
                graph_lines.append(f"{surface} - talossa")
                graph_sources.add(surface)
    (workspace / "word-graph.md").write_text("\n".join(graph_lines) + "\n", encoding="utf-8")
    (workspace / "grammar-guides" / "genitive.md").write_text(
        "---\n"
        "id: nominal-genitive\n"
        "form: nominal:genitive\n"
        "summary: The genitive often shows possession or a close relationship.\n"
        "example: Talon ovi. | The door of the house.\n"
        "example: Kirjan kansi. | The cover of the book.\n"
        "---\n\n"
        "# Genetiivi\n\n"
        "Use the genitive to connect one noun to another.\n",
        encoding="utf-8",
    )
    return [word for word, _stem, _meaning in words]


def build_fixture(workspace: Path) -> FixturePaths:
    """Create an independent, repeatable browser-test fixture in ``workspace``."""
    workspace = workspace.resolve()
    if workspace.exists() and any(workspace.iterdir()):
        raise ValueError(f"fixture workspace must be empty: {workspace}")
    workspace.mkdir(parents=True, exist_ok=True)

    words = _write_content_sources(workspace)
    run_import(workspace)
    user_database = workspace / "data" / "users.sqlite"
    initialize_progress_database(user_database)
    initialize_accounts(user_database)
    user = create_user(user_database, TEST_USERNAME, TEST_PASSWORD)

    with open_connection(user_database) as connection:
        for word in words:
            score = 3 if word == "talo" else 2
            connection.execute(
                "INSERT INTO card_progress (user_id, card_type, base_word, target_form, score) VALUES (?, 'vocabulary', ?, '', ?)",
                (user.id, word, score),
            )
        connection.execute(
            "INSERT INTO card_progress (user_id, card_type, base_word, target_form, score) VALUES (?, 'word_form', 'talo', 'nominal:genitive', 3)",
            (user.id,),
        )

    return FixturePaths(workspace, workspace / "data" / "content.sqlite", user_database)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build disposable ToistoKone data for Playwright browser checks")
    parser.add_argument("--workspace", type=Path, required=True, help="empty temporary directory for generated test data")
    arguments = parser.parse_args()
    fixture = build_fixture(arguments.workspace)
    print(f"Fixture content database: {fixture.content_database}")
    print(f"Fixture user database: {fixture.user_database}")


if __name__ == "__main__":
    main()
