# Persist Content Health Findings

## Problem

Browser Content Health recomputes sentence support across all generated forms on
every request, causing the administrator view to stall as content grows.

## Desired behavior

The import pipeline stores global Content Health and learning-path readiness
findings in content SQLite. Browser APIs read that snapshot and apply only
lightweight user-specific ranking.

## Scope

- Persist global and per-path audit findings during content imports.
- Read stored findings in administrator-only APIs.
- Return a clear rerun-pipeline response for older content databases.

## Acceptance criteria

- Content Health does no form/sentence analysis at request time.
- Existing ranking by focus words, recent practice, and frequency remains.
- Import reports retain their existing diagnostics.

## Status

Implemented.
