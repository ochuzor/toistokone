# Add a question-particle awareness guide

## Problem

The `-ko/-kö` yes/no question particle is useful to recognize but too
deducible from a known finite form to justify dedicated cards for every verb.

## Desired behavior

Teach the particle once as an awareness-only grammar guide, then retain it
under the existing contextual help control without adding cards or scores.

## Scope

- Add reusable awareness-guide metadata with several card-form triggers.
- Trigger the first `-ko/-kö` introduction from active present singular verb
  cards.
- Keep awareness tips out of automatic sentence-cloze introductions while
  retaining them in contextual help.

## Constraints

Do not generate question-particle forms, change Kaikki extraction, or alter
quiz selection, scoring, or mastery.

## Acceptance criteria

- The guide appears once before an eligible present singular verb prompt.
- It does not introduce itself before score-3 sentence-cloze cards.
- It remains available from `?` on all matching cards after acknowledgement.

## Status

Implemented.
