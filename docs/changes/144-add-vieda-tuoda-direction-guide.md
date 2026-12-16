# Add a `viedä` / `tuoda` direction guide

## Problem

The related verbs *viedä* and *tuoda* are easier to remember together, but learners need a concise reminder that their distinction is direction of movement.

## Desired behavior

Introduce an awareness guide on the first present-tense form card for either verb, then keep it under the normal `?` reminder control on their present-tense cards.

## Scope

- Add a word-targeted Markdown awareness guide for *viedä* and *tuoda*.
- Include direction, useful examples, present-tense comparison, and the “Easy way to remember” commands.

## Constraints

- No dedicated quiz type, selection change, or progress migration.
- Do not attach the guide to other present-tense verbs.

## Acceptance criteria

- The guide attaches only to targeted present-tense *viedä*/*tuoda* cards.
- It uses the existing one-time introduction and later `?` behavior.
- The pipeline validates and stores the guide.

## Status

Implemented.
