# Add form-introduction fairness

## Problem

Newly eligible form cards can repeatedly lose the reserved introduction slot to
more frequent forms and never be introduced.

## Desired behavior

After a form remains eligible and unintroduced through three successfully
issued batches, it becomes overdue and takes the next reserved new-form slot,
oldest available first.

## Scope

- Persist per-user waiting state for eligible form cards.
- Advance or clear the state only after a batch is issued successfully.
- Keep existing quotas and ordinary active-set/frequency ordering before a form
  becomes overdue.

## Constraints

- Do not change vocabulary selection, score quotas, or learning-journey gates.
- An issued form is considered introduced even if it is not answered.

## Acceptance criteria

- An eligible unintroduced form becomes overdue after three issued batches.
- Overdue forms outrank ordinary new forms globally and oldest forms win.
- Waiting state is isolated per user and resets when eligibility is lost.

## Status

Implemented
