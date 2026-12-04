# Add negative verb awareness guides

## Problem

Negative conditional, present passive, and imperative constructions occur in
contextual sentences but do not need dedicated cards. They should be explained
only after learners know their affirmative foundations.

## Desired behavior

Introduce the affirmative conditional with its existing cards. Show negative
conditional, present passive, and imperative tips only on matching score-3
sentence-cloze cards after their prerequisite guides have been seen.

## Scope

- Add conditional and three negative-context grammar guides.
- Add validated `requires` guide metadata and prerequisite-aware delivery.
- Import Kaikki-verified multi-word negative surfaces and count them as tracked
  in Content Health.

## Constraints

- Do not create new scoreable cards or alter queue selection.
- Exclude negative perfect/pluperfect constructions.

## Acceptance criteria

- A learner first sees the conditional guide on a conditional card.
- Each negative reminder appears only on its matching contextual sentence and
  only after its affirmative prerequisite has been acknowledged.
- Matching negative constructions are not reported as untracked.

## Status

Implemented
