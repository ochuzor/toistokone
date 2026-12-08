# Retire automatic passage breaks

## Problem

The old familiarity-gated `passages/` breaks and the new learning-path-unlocked
Reading library offer competing long-form reading experiences.

## Desired behavior

Reading-library texts are the only long-form reading feature. Practice retains
short translated sentence breaks. Existing authored `passages/` files remain on
disk but are ignored.

## Scope

- Remove passage scheduling, APIs, practice UI, and content import.
- Store generated Reading texts in dedicated content tables.
- Preserve existing user passage-reading rows without using or deleting them.
- Update tests and user-facing documentation.

## Constraints

- Do not delete or move authored legacy passage files.
- Do not alter ordinary sentence-break behavior or reading-text unlock rules.

## Acceptance criteria

- No practice queue can schedule or display a legacy passage.
- Pipeline ignores `passages/` and imports only generated reading texts.
- Reading texts remain available and unlock at their current 70% milestone.
- Existing saved queues are safely invalidated by a schema-version change.

## Status

Implemented
