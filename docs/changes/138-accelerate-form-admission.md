# Accelerate form admission after base-vocabulary progress

## Problem

An active learning set can develop strong base-vocabulary progress while only
one new form enters each batch. Its eligible-form total then grows much faster
than the forms actually reaching practice.

## Desired behavior

Once the active path's current set has at least 60% of base cards at score 2 or
above, reserve a second never-practised form slot when one is available. Both
form slots replace score-3 reinforcement only. Report eligible form progress
separately from cards actually admitted to practice.

## Scope

- Keep one below-threshold form reservation; its current-set/earlier-set
  fairness policy is refined by `140-balance-current-and-overdue-form-admission.md`.
- Keep the score-1/2 review quota and base-word reservations unchanged.
- Keep the 40% path-completion requirement based on eligible form cards.
- Expose admitted-form counts in learning-path progress views.
- Label set completion as a base-vocabulary milestone and show eligible-form
  progress separately from admitted-form mastery.

## Constraints

- Do not change standalone-set or free-practice selection.
- Do not alter scoring, cooldowns, grammar-frontier rules, or completion gates.

## Acceptance criteria

- A qualifying active-path batch admits two new forms when two are available.
- The additional admission replaces only a score-3 reinforcement card.
- A single available form leaves the unneeded slot as score-3 reinforcement.
- Path views distinguish eligible forms from admitted forms.
- Path views make clear that reaching a set’s base milestone opens the next set
  while its forms remain in practice.

## Status

Implemented
