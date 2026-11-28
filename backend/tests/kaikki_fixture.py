from __future__ import annotations

import json
from pathlib import Path


def write_kaikki(root: Path) -> None:
    lexicon = root / "lexicon"
    lexicon.mkdir(exist_ok=True)
    entries = [
        {"word": "talo", "lang_code": "fi", "pos": "noun", "forms": [
            {"form": "talo", "source": "declension", "tags": ["nominative", "singular"]},
            {"form": "talot", "source": "declension", "tags": ["nominative", "plural"]},
            {"form": "talon", "source": "declension", "tags": ["genitive", "singular"]},
            {"form": "taloa", "source": "declension", "tags": ["partitive", "singular"]},
            {"form": "talossa", "source": "declension", "tags": ["inessive", "singular"]},
            {"form": "talosta", "source": "declension", "tags": ["elative", "singular"]},
            {"form": "taloon", "source": "declension", "tags": ["illative", "singular"]},
            {"form": "talolla", "source": "declension", "tags": ["adessive", "singular"]},
            {"form": "talolta", "source": "declension", "tags": ["ablative", "singular"]},
            {"form": "talolle", "source": "declension", "tags": ["allative", "singular"]},
            {"form": "talona", "source": "declension", "tags": ["essive", "singular"]},
            {"form": "taloksi", "source": "declension", "tags": ["translative", "singular"]},
            {"form": "talojen", "source": "declension", "tags": ["genitive", "plural"]},
            {"form": "taloja", "source": "declension", "tags": ["partitive", "plural"]},
            {"form": "taloissa", "source": "declension", "tags": ["inessive", "plural"]},
            {"form": "taloista", "source": "declension", "tags": ["elative", "plural"]},
            {"form": "taloihin", "source": "declension", "tags": ["illative", "plural"]},
            {"form": "taloilla", "source": "declension", "tags": ["adessive", "plural"]},
            {"form": "taloilta", "source": "declension", "tags": ["ablative", "plural"]},
            {"form": "taloille", "source": "declension", "tags": ["allative", "plural"]},
        ]},
        {"word": "ruoka", "lang_code": "fi", "forms": [
            {"form": "ruoka", "source": "declension", "tags": ["nominative", "singular"]},
            {"form": "ruoat", "source": "declension", "tags": ["nominative", "plural"]},
            {"form": "ruoan", "source": "declension", "tags": ["genitive", "singular"]},
            {"form": "ruokaa", "source": "declension", "tags": ["partitive", "singular"]},
            {"form": "ruoassa", "source": "declension", "tags": ["inessive", "singular"]},
            {"form": "ruoasta", "source": "declension", "tags": ["elative", "singular"]},
            {"form": "ruokaan", "source": "declension", "tags": ["illative", "singular"]},
        ]},
        {"word": "auto", "lang_code": "fi", "forms": [
            {"form": "auto", "source": "declension", "tags": ["nominative", "singular"]},
            {"form": "autot", "source": "declension", "tags": ["nominative", "plural"]},
            {"form": "auton", "source": "declension", "tags": ["genitive", "singular"]},
            {"form": "autoa", "source": "declension", "tags": ["partitive", "singular"]},
            {"form": "autossa", "source": "declension", "tags": ["inessive", "singular"]},
            {"form": "autosta", "source": "declension", "tags": ["elative", "singular"]},
            {"form": "autoon", "source": "declension", "tags": ["illative", "singular"]},
        ]},
        {"word": "hyvä", "lang_code": "fi", "pos": "adj", "forms": [
            {"form": "hyvä", "source": "declension", "tags": ["nominative", "singular"]},
            {"form": "parempi", "tags": ["comparative"]},
            {"form": "paras", "tags": ["superlative"]},
        ]},
        {"word": "tehdä", "lang_code": "fi", "forms": [
            {"form": "teen", "source": "conjugation", "tags": ["indicative", "present", "first-person", "singular"]},
            {"form": "teet", "source": "conjugation", "tags": ["indicative", "present", "second-person", "singular"]},
            {"form": "tekee", "source": "conjugation", "tags": ["indicative", "present", "third-person", "singular"]},
            {"form": "teemme", "source": "conjugation", "tags": ["indicative", "present", "first-person", "plural"]},
            {"form": "teette", "source": "conjugation", "tags": ["indicative", "present", "second-person", "plural"]},
            {"form": "tekevät", "source": "conjugation", "tags": ["indicative", "present", "third-person", "plural"]},
            {"form": "tein", "source": "conjugation", "tags": ["indicative", "past", "first-person", "singular"]},
            {"form": "teit", "source": "conjugation", "tags": ["indicative", "past", "second-person", "singular"]},
            {"form": "teki", "source": "conjugation", "tags": ["indicative", "past", "third-person", "singular"]},
            {"form": "teimme", "source": "conjugation", "tags": ["indicative", "past", "first-person", "plural"]},
            {"form": "teitte", "source": "conjugation", "tags": ["indicative", "past", "second-person", "plural"]},
            {"form": "tekivät", "source": "conjugation", "tags": ["indicative", "past", "third-person", "plural"]},
            {"form": "tekisin", "source": "conjugation", "tags": ["conditional", "present", "first-person", "singular"]},
            {"form": "tekisit", "source": "conjugation", "tags": ["conditional", "present", "second-person", "singular"]},
            {"form": "tekisi", "source": "conjugation", "tags": ["conditional", "present", "third-person", "singular"]},
            {"form": "tekisimme", "source": "conjugation", "tags": ["conditional", "present", "first-person", "plural"]},
            {"form": "tekisitte", "source": "conjugation", "tags": ["conditional", "present", "second-person", "plural"]},
            {"form": "tekisivät", "source": "conjugation", "tags": ["conditional", "present", "third-person", "plural"]},
            {"form": "tehdään", "source": "conjugation", "tags": ["indicative", "present", "passive"]},
            {"form": "en tekisi", "source": "conjugation", "tags": ["conditional", "negative", "present", "first-person", "singular"]},
            {"form": "olisin tehnyt", "source": "conjugation", "tags": ["conditional", "perfect", "first-person", "singular"]},
            {"form": "tehtäisiin", "source": "conjugation", "tags": ["conditional", "passive", "present"]},
            {"form": "en tehnyt", "source": "conjugation", "tags": ["indicative", "negative", "past", "first-person", "singular"]},
            {"form": "tehtiin", "source": "conjugation", "tags": ["indicative", "passive", "past"]},
        ]},
    ]
    (lexicon / "kaikki.org-dictionary-Finnish-words.jsonl").write_text("".join(json.dumps(entry) + "\n" for entry in entries), encoding="utf-8")
