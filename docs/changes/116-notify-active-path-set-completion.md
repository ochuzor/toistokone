# Notify active-path set completion in Practice

## Problem

Practice does not tell a learner when the current set in an active learning
path reaches its completion threshold, even when the next set is ready.

## Desired behavior

Show one persisted Practice milestone after an active path's current set reaches
70% of its meaning cards at score 2 or above. The learner may advance to the
next set or continue practising without being interrupted again.

## Scope

- Add per-user acknowledgement state for active path/set milestones.
- Return a pending completion notice through a Practice API.
- Show the notice before optional word connections and reading breaks.
- Refresh the queue after the learner explicitly advances.

## Constraints

- Do not change path completion thresholds or auto-advance paths.
- Do not notify standalone or inactive learning sets.
- A final set still receives a milestone but offers no path-advance action.

## Acceptance criteria

- A completed current path set produces one durable Practice notice.
- Dismissing it preserves the current practice queue.
- Advancing selects the next set and loads a queue for the new context.
- Automated tests cover eligibility and acknowledgement persistence.

## Status

Implemented
