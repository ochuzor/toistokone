# Improve reading-path source resolution

## Problem

Real reading texts contain dates, domains, proper names, fixed expressions, and
inflected forms that Kaikki cannot always resolve automatically. These should
not either become accidental cards or prevent useful text from generating.

## Desired behavior

The generator ignores non-vocabulary material, recognizes dictionary phrases,
and accepts explicit source-local form resolutions. Sources may retain optional
provenance metadata for future use.

## Scope

- Ignore numeric/date tokens, domains, and capitalized hyphenated compounds.
- Match known multiword dictionary entries before Kaikki lookup.
- Add optional `source:` and repeatable `resolve:` source metadata.
- Persist source metadata in generated content without displaying it.

## Constraints

- Override targets must already exist in `dictionary.txt`.
- Unresolved ordinary vocabulary remains a generation blocker.
- Failed runs must retain prior generated artifacts.

## Acceptance criteria

- `tänä vuonna` is emitted as one known learning item.
- Explicit mappings resolve otherwise ambiguous or unsupported forms.
- Non-vocabulary items appear separately in the report and do not block output.
- Optional source metadata survives generated-content import.

## Status

Implemented
