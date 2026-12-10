# Cache Kaikki meaning suggestions

## Problem

Every Kaikki meaning-suggestion mode scans the full JSONL source, even when a
previous command has already resolved the same words. The source is large, so
repeated review runs are unnecessarily slow.

## Desired behavior

Build an ignored, disposable SQLite cache of usable Kaikki lemma glosses and
requested surface mappings. Reuse it for frequency, learning-set, passage, and
word-list suggestions. Rebuild it automatically when the Kaikki source changes;
new base words reuse the cached lemma index, while new form or normalized
spelling lookups are indexed only once.

## Scope

- Add a source-signatured `data/kaikki-meanings.sqlite` cache.
- Route every suggestion mode through the shared lookup.
- Preserve existing reports, matching rules, and manual-review outcomes.
- Document cache behavior and add regression coverage.

## Constraints

- The cache is derived data and must not be committed.
- The first run after a source change may still scan the full source.
- Do not change `dictionary.txt` or suggestion report contents.

## Acceptance criteria

- Repeating a suggestion command reuses the cache without rescanning Kaikki.
- Changed Kaikki input rebuilds the cache automatically.
- All suggestion modes retain their existing output behavior.
- Relevant tests pass.

## Status

Implemented.
