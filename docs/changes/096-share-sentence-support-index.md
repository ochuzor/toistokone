# Share Sentence-Support Indexes During Content Import

## Problem

The pipeline repeatedly tokenizes and scans the same imported sentences for content health, learning-path readiness, set coverage, recommendations, and database output. As the sentence collection grows, those repeated passes make imports slower than necessary.

## Desired behavior

Build one import-scoped sentence-support index after sentence parsing. Reuse it for exact single-token support lookups and retain the existing exact multiword-surface matching behavior.

## Scope

- Add a reusable sentence-support index in the content-health module.
- Reuse it while calculating content health, path readiness, learning-set coverage, recommendation context, and persisted sentence tokens.
- Add regression coverage for token and multiword support matching.
- Record the architecture change and completed backlog item.

## Constraints

- Do not change sentence matching, report results, recommendation ranking, or database schema.
- Keep the index import-scoped; do not persist new progress or content data.
- Preserve support for exact multiword forms such as negative verb constructions.

## Acceptance criteria

- A content import constructs sentence token/support data once and reuses it across the affected analyses.
- Single-token and multiword support counts remain unchanged.
- Relevant pipeline, recommendation, quiz, and content-health tests pass.

## Status

Implemented.
