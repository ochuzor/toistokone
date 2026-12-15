# Balance current and overdue form admission

## Problem

New form cards from an active learning path were selected globally by overdue
status. Older released sets could therefore keep taking the only form slot,
leaving the current set's eligible forms unintroduced while its base vocabulary
advanced.

## Desired behavior

Below 60% current-set base-card progress, alternate the reserved form slot
between a current-set form and the oldest overdue form from an earlier released
set. At 60% or above, reserve one slot for each group. Use the other group as a
fallback if the preferred group is empty; otherwise keep the slot for score-3
reinforcement.

## Scope

- Mark form candidates belonging to the active path's current set.
- Persist per-user, per-path-step below-threshold slot cadence.
- Apply the policy only to active learning paths.
- Cover selection and persistence with automated tests.
- Update the backlog and selection documentation.

## Constraints

Keep score-1/2 review quota, base-vocabulary admission, form prerequisites,
and score-3 reinforcement behavior unchanged outside the replaced form slots.

## Acceptance criteria

- Current-set forms receive their scheduled introduction opportunities.
- Earlier overdue forms continue to receive predictable opportunities.
- At the 60% milestone, both groups can enter the same batch.
- Cadence is isolated by user, path, and current set.

## Status

Implemented; earlier-set selection is refined by
`141-fairly-distribute-earlier-set-form-admission.md`.
