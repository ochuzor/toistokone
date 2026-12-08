# Continue prior learning-set base introductions

## Problem

Once a later learning-path set becomes current, the previous base words can
remain at score 0 while the new set continually supplies the reserved base
introduction slot. The path detail also passed a set ID, rather than its words,
when calculating that set's introduced form progress.

## Desired behavior

Reserve one score-0 base-word slot for the current set in every active-path
batch. Every third successfully issued batch, reserve one additional score-0
base word from the least-covered earlier released set. If the current set has
no new base words, use its ordinary slot for an earlier released set. Continue
to give unused reservations back to score-3 reinforcement.

## Scope

- Persist a per-user, per-path, per-current-set issued-batch cadence.
- Correct per-step form progress to filter by the actual words in the step.
- Update the selection, product, and technical documentation.

## Constraints

- Preserve existing form introduction, review quotas, cooldowns, mastery, and
  path-completion thresholds.
- Advance cadence only after the backend successfully issues questions.

## Acceptance criteria

- Current-set base words continue to enter every active-path batch when available.
- Every third issued batch also includes a base word from an earlier released
  set, favoring the lowest score-1+ coverage and then path order.
- The current set's own cadence starts at zero when it becomes current.
- Set details report form cards introduced for that set correctly.

## Status

Implemented
