# Add Learning-Path Content Readiness

## Problem

Global Content Health does not show whether a specific learning path has enough
profiles, compatible words, and sentence support for the grammar it can reach.

## Desired behavior

Report advisory readiness warnings for each path in the import report and the
administrator-only Content Health page.

## Scope

- Assess member base words and only form families reachable under each path's
  grammar thresholds and five-compatible-word gate.
- Report missing profiles, sentence support gaps, and families that cannot open.
- Keep findings advisory; imports still succeed.

## Acceptance criteria

- The Markdown report has a navigable section per path.
- Administrators can inspect selected path findings in Content Health.
- Forms outside reachable grammar waves are excluded.

## Status

Implemented.
