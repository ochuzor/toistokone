# Add a question-particle awareness guide

## Problem

The `-ko/-kö` yes/no question particle is useful to recognize but too
deducible from a known finite form to justify dedicated cards for every verb.

## Desired behavior

Teach the particle once as an awareness-only grammar guide, then retain it
under the existing contextual help control without adding cards or scores.

## Scope

- Add reusable awareness-guide metadata with a sentence-specific trigger.
- Trigger the first `-ko/-kö` introduction only when a contextual cloze
  sentence contains a recognised question-particle surface.
- Keep the guide available from contextual help on those matching cards.

## Constraints

Do not generate question-particle forms, change Kaikki extraction, or alter
quiz selection, scoring, or mastery.

## Acceptance criteria

- The guide appears only for a contextual sentence with a recognised `-ko/-kö`
  surface and a tracked stem.
- Ordinary present-tense statement cards do not show the guide.
- It remains available from `?` on that matching card after acknowledgement.

## Status

Implemented.
