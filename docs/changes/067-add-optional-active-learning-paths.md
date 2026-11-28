# Add optional active learning paths

## Problem

Learning paths currently describe progress but cannot guide the active learning
set, leaving learners to select every path step manually.

## Desired behavior

A learner may opt into one path. Starting it activates its current available
set; after completing that set, the learner explicitly continues to the next
one. Leaving the path returns to ordinary free practice.

## Scope

- Persist one optional active path and its current set in `progress.sqlite`.
- Add API actions to start/leave a path and continue it after completion.
- Show path status and controls on learning-path pages and Home.
- Clear path mode if a learner manually selects an unrelated set or clears the
  active set.

## Constraints

Keep existing 70% vocabulary / 40% form thresholds, active-set prioritization,
review selection, form staging, and free-practice behavior unchanged. A missing
path after an import is treated as inactive.

## Acceptance criteria

- Starting a path makes its current available set active.
- Completing a step exposes an explicit continue action for the next set.
- Leaving a path clears its active set and restores free practice.
- Manual unrelated set selection exits path mode.

## Status

Implemented.
