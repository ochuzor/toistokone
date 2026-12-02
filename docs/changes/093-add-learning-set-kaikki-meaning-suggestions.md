# Add Learning-Set Kaikki Meaning Suggestions

## Problem

New learning sets can contain many words absent from `dictionary.txt`, causing
pipeline validation to fail before their translations can be reviewed.

## Desired behavior

Generate a review-only Kaikki report for one Markdown learning set. Separate
direct dictionary-ready headwords, inflected entries that should use a base
word, and entries requiring manual review.

## Scope

- Add `--learning-set SET_ID` to the existing Kaikki suggestion command.
- Write ignored set-specific Markdown and dictionary-ready text reports.
- Preserve the existing frequency-ranked suggestion mode.

## Constraints

The command must not edit `dictionary.txt`, learning sets, pipeline content,
or learner progress. Ambiguous, multi-word, and likely misspelled entries must
remain manual review items.

## Acceptance criteria

- A missing direct Kaikki lemma receives concise dictionary-ready glosses.
- A unique inflected surface recommends its base lemma instead of adding the
  surface as a headword.
- Multi-word, ambiguous, unrecognised, and likely diacritic-mismatched entries
  are clearly reported without automatic dictionary output.
- The existing frequency-ranked mode remains unchanged.

## Status

Implemented.
