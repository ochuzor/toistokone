# Retire word-connection interludes

## Problem

The optional word-connection exposure feature does not match the intended way
to build familiarity with related Finnish words.

## Desired behavior

Practice, imports, and user progress must no longer create, schedule, or show
word-connection interludes. Grammar guidance, sentence notes, landmarks, and
reading breaks continue unchanged.

## Scope

- Remove the Markdown source, pipeline parser, generated content tables, API,
  frontend state and UI, and feature-specific tests.
- Invalidate saved queues containing retired interludes.
- Update current documentation and backlog records.

## Constraints

- Preserve unrelated dictionary and sentence edits.
- Do not alter existing progress data; obsolete connection-prompt rows remain
  inert in already-created progress databases.

## Acceptance criteria

- The pipeline no longer reads `word-connections/` or creates connection tables.
- Practice proceeds from path milestones to ordinary sentence breaks only.
- No word-connection endpoint, UI, or saved-queue state remains.

## Status

Implemented
