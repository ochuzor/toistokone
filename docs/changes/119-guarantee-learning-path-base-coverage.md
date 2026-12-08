# Guarantee learning-path base-vocabulary coverage

## Problem

An active learning path can have many score-0 base words while form cards from
already-mastered words fill score-1/2 review and score-3 reinforcement slots.
The existing form reservation does not guarantee that a new base word appears.

## Desired behavior

Keep the gradual 20-card practice rhythm while reserving one base-foundation
slot for a score-0 word from the least-covered released set in an active path.

## Scope

- Add an active-path-only base-word reservation alongside the existing form
  reservation.
- Balance released sets by the share of base words at score 1 or above; the
  current set wins equal coverage.
- Return the unused slot to score-3 reinforcement when no score-0 released
  base word remains.

## Constraints

- Preserve score-1/2 review, scoring, cooldowns, form unlocks, focus requests,
  standalone-set behavior, and free practice.
- Do not add persistent state or alter learning-path completion thresholds.

## Acceptance criteria

- A full active-path batch with candidates includes one reserved score-0 base
  word and one reserved new form, each replacing score-3 reinforcement.
- A lower-covered released set wins the base reservation; the current set wins
  an equal-coverage tie.
- Without eligible released score-0 vocabulary, the existing selection mix is
  preserved.

## Status

Implemented; superseded by `122-continue-prior-learning-set-base-introductions.md`
