# Add Kaikki meaning suggestions

## Problem

Entering concise English meanings for every new vocabulary word manually is
slow, while Kaikki already contains English glosses that are often too broad
or detailed to import directly.

## Desired behavior

Provide a one-time, review-first generator for concise meaning suggestions for
words absent from `dictionary.txt`.

## Scope

- Use the frequency list to limit candidate headwords.
- Keep usable lemma senses, excluding inflection-only and clearly non-core
  senses such as rare, archaic, or obsolete meanings.
- Deduplicate and cap concise glosses per word in a Markdown review file plus
  a dictionary-ready plain-text companion file for selective copying.
- Remove parenthetical editorial and usage-note text from glosses before output.
- Show byte-based Kaikki scan progress at 10% increments when run from the CLI.
- Keep `dictionary.txt` authoritative: never overwrite or automatically add to
  it.

## Constraints

Do not change the current import pipeline, existing vocabulary meanings, quiz
behavior, or dictionary format until this deferred change is implemented.

## Acceptance criteria

- The generated suggestions contain only dictionary-missing words.
- Existing `dictionary.txt` entries are never changed.
- A user can review, edit, and manually add suggestions before a normal import.
- The plain-text companion uses the existing `dictionary.txt` line format.

## Status

Implemented.
