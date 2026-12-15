# Persistent grammar focus for learning paths

## Problem

Once a longer learning path opened several grammar families, new form cards could jump between them from one batch to the next. The learner could see many form types in a short period without a clear current topic.

## Desired behavior

An active learning path keeps one grammar family as its current focus. New form-card slots admit only that family until the learner has attempted a small, varied pass: up to 12 distinct cards and at least one attempt for every form type available when the pass began. Existing introduced forms remain eligible for ordinary review and reinforcement.

## Scope

- Persist focus state per user and learning path.
- Advance focus in grammar-wave order; after a completed cycle, select the least-admitted eligible family.
- Display the compact current focus on Practice and in the journey summary.
- Leave standalone learning sets and free practice unchanged.

## Constraints

- Preserve existing one/two active-path form admission slots and the 60% second-slot threshold.
- Do not reset progress or require a content import.

## Acceptance criteria

- New active-path form cards remain in one family across batches until its pass is complete.
- A completed pass moves to the next eligible family on the next issued batch.
- Review, reinforcement, cloze, and sentence behavior remain cross-family.
- Focus state and UI are user-scoped.

## Status

Implemented.
