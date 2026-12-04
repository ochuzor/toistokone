# Add word-list Kaikki meaning suggestions

## Problem

Adding a hand-picked collection of Finnish words to the dictionary requires
looking up and formatting each meaning manually.

## Desired behavior

One review-only command accepts a one-word-per-line text file and produces a
Markdown report of Kaikki-resolved, dictionary-ready base words.

## Scope

- Add `--words PATH` to the Kaikki meaning-suggestion command.
- Resolve unambiguous inflected forms to base lemmas and separate known entries,
  suggested additions, and manual-review items.
- Ignore blank lines and comments, preserve first-seen order, and never edit
  `dictionary.txt` automatically.

## Constraints

- Existing entries are skipped rather than merged or duplicated.
- Ambiguous, unavailable, and multi-word input remains manual review.
- Reuse existing gloss filtering and full-scan progress output.

## Acceptance criteria

- A word-list report supplies copy-ready `word - meaning` additions.
- Known base words are shown only under **Already in dictionary**.
- Inflected input resolves to a usable base word when Kaikki is unambiguous.

## Status

Implemented
