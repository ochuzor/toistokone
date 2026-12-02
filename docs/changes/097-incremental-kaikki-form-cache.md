# Incremental Kaikki Form Cache

## Problem

The 4.4 GB Kaikki JSONL source is scanned again whenever the requested vocabulary changes because `kaikki-forms.sqlite` is keyed to the complete requested-word set. Adding one ordinary dictionary word therefore repeats a costly source scan and rebuilds the small subset cache.

## Desired behavior

After one source-version-specific preparation pass, adding ordinary dictionary headwords should retrieve only their relevant Kaikki entries and append their derived forms to the reusable cache. Removing words must not require a rebuild: unused cached entries are harmless because imports query only current vocabulary. A changed Kaikki source must still invalidate and rebuild the generated caches safely.

## Scope

- Add an ignored Kaikki entry-location cache, keyed by normalized Finnish headword and pronoun-template ownership, with source signature metadata.
- Build or refresh that locator once per source version using byte offsets into the JSONL source.
- Change the form cache to record indexed requests and append only previously unseen requested lemmas or imperative requirements.
- Retain the current full-scan fallback for a requested lemma that cannot be resolved through the locator, preserving form/template edge cases.
- Update progress messages, import reporting, documentation, backlog, and regression tests.

## Constraints

- Preserve current generated forms, alternatives, pronoun ownership, imperative and possessive awareness surfaces, and cache invalidation when the Kaikki source changes.
- Keep all generated caches under `data/` and ignored by Git.
- Do not build a database of every Kaikki form surface; the locator must stay materially smaller than the source file.
- Do not alter user progress, content schema, or the recommendation-lemma cache in this slice.

## Acceptance criteria

- The first import for a source version builds the locator and required subset forms.
- A later import that adds an ordinary headword reuses the locator and adds only the missing requested forms without rescanning the entire source.
- A source change atomically replaces each generated cache; an older form cache is not reused with the new source.
- Existing Kaikki form, pronoun, imperative, and pipeline regression tests pass, with new coverage for incremental additions and fallback behavior.

## Status

Implemented.
