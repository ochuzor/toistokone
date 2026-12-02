# Document Project Maintenance Commands

## Problem

Useful project commands were documented in scattered README paragraphs, making
it difficult to discover the Kaikki suggestion tools and understand which
commands change content or require follow-up work.

## Desired behavior

Provide one visible, task-oriented README command guide for local development,
content preparation, account management, and deployment maintenance.

## Scope

- Document every supported public project command with its purpose and result.
- Clearly distinguish review-only, destructive, one-time, routine, and
  production-only commands.
- Keep detailed import and deployment explanations in their existing sections.

## Constraints

Do not document internal modules or test fixtures as public maintenance tools.
The guide describes existing behavior only.

## Acceptance criteria

- All README commands match the current CLI help or package scripts.
- Both Kaikki suggestion modes are easy to find and explain their output.
- The guide states when the pipeline or an application restart is required.

## Status

Implemented.
