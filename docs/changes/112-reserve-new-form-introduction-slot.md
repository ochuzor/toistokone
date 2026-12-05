# Reserve a new-form introduction slot

## Problem

Eligible score-0 form cards can wait indefinitely while score-1/2 and score-3
reviews fill each batch.

## Desired behavior

When a never-practised eligible form exists, introduce one per batch without
reducing the score-1/2 review quota.

## Scope

- Reserve one score-0 form slot by reducing score-3 reinforcement by one.
- Reuse active-set and exact-form-frequency ranking.
- Keep at most five score-0 cards per batch.

## Constraints

- Do not reserve slots for vocabulary or previously attempted score-0 forms.
- Do not add availability-age persistence in this slice.

## Acceptance criteria

- A full batch has one new form, 70% score-1/2 cards, and one fewer score-3 card.
- Batches without a new form retain the former review quotas.
- A batch never contains more than five score-0 cards or duplicate cards.

## Status

Implemented
