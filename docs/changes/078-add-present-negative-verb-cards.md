# Add present-negative verb cards

## Problem

Finnish present-tense negatives are common but are excluded from generated verb cards, leaving learners without practice for constructions such as *en tee* and *eivät ole*.

## Desired behavior

Generate six full present-indicative negative constructions for each usable verb and quiz them as complete answers after the matching affirmative present stage.

## Scope

- Add singular and plural present-negative slots only.
- Stage each group after its affirmative present counterpart.
- Add a first-use grammar guide explaining the negative verb and connegative main verb.

## Constraints

Do not add standalone negative-verb cards or past, conditional, passive, perfect, or other multi-word negative constructions.

## Acceptance criteria

- `tehdä` generates cards including `en tee` and `eivät tee`.
- `olla` generates `eivät ole` when supplied by Kaikki.
- Negative singular and plural groups unlock in the approved order.
- The guide appears on a learner's first negative-present card.

## Status

Implemented.
