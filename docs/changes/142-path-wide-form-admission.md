# Path-wide form admission

## Problem

Learning-path form admission was split into current- and earlier-set slots.
That made chapter-level scheduling compete with the path-wide grammar frontier
and repeatedly required fairness rules to decide which set should win.

## Desired behavior

Learning sets deliver new vocabulary. Active paths admit forms across all
released, mastered words to build grammar breadth: select the least-admitted
open grammar family, then exact form type, then compatible base word with the
least form exposure. Reserve one slot per batch, and two after 60% of released
base vocabulary reaches score 2 or higher.

## Scope

- Replace active-path per-set form cadence and overdue selection.
- Preserve existing form eligibility, grammar waves, review quotas, and base
  vocabulary admission.
- Keep standalone and free-practice form fairness unchanged.
- Clarify learner-facing path wording and update scheduler documentation.

## Acceptance criteria

- Active-path admissions are not determined by learning-set age or size.
- Grammar families, exact form types, and base words all receive breadth-aware
  admission opportunities.
- A mature released path can admit two new forms per batch.
- Existing user scores and form-introduction history remain intact.

## Status

Implemented
