# Separate single-word Tatoeba entries

**Status:** Completed

## Problem

Single-word utterances such as `Jää`, `Pysy`, and `Kauhea!` are useful but are
mixed into the very-simple sentence tier.

## Desired behavior

Write qualifying one-token Finnish entries into their own import-ready source,
separate from the multi-token sentence tiers.

## Scope

- Add `sentences/tatoeba-single-word.txt` to default tiered extraction output.
- Route exactly one tokenizer-recognized Finnish word token there, including
  punctuated entries.
- Keep all outputs mutually exclusive and preserve frequency validation,
  duplicate merging, reporting, and overwrite protection.

## Constraints

- Keep the normal import pipeline unchanged.
- Retain the existing three multi-token tiers and legacy single-output mode.

## Acceptance criteria

- A qualifying punctuated one-word entry appears only in the new source.
- Unknown one-word entries are rejected.
- The new source is covered by report totals, overwrite protection, and the
  combined import test.
