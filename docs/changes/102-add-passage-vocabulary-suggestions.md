# Add passage vocabulary suggestions

## Problem

Adding vocabulary from a reading passage manually is slow, especially when the
passage contains inflected forms rather than dictionary headwords.

## Desired behavior

One review-only command accepts an authored Markdown passage and produces a
Markdown vocabulary report with new, dictionary-ready base-word entries.

## Scope

- Extend the existing Kaikki meaning-suggestion command with `--passage PATH`.
- Read text paragraphs from one file under `passages/`, ignoring metadata and
  headings.
- Resolve unique Kaikki base forms, reuse existing dictionary meanings, and
  report ambiguous or unresolved tokens for manual review.
- Preserve first-seen base-word order and never modify source content or the
  dictionary automatically.

## Constraints

- Reuse the existing Kaikki gloss filtering and full-scan progress reporting.
- Copy-ready output excludes words whose base lemma is already in
  `dictionary.txt`.
- The feature is not part of the import pipeline and does not touch learner
  progress.

## Acceptance criteria

- Inflected passage tokens can produce base-form dictionary entries.
- Existing entries remain separate from suggested additions in the review
  report.
- Invalid files outside `passages/` fail with a clear error.

## Status

Implemented
