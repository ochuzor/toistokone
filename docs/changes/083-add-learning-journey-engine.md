# Add learning journey engine

## Problem

Learning-path set progression, form staging, and quiz eligibility are currently separate rules. They cannot express a path-wide grammar frontier that introduces form families gradually as vocabulary breadth grows.

## Desired behavior

Use a distinct journey engine to coordinate sequential path sets, grammar waves, standalone-set practice, and free-range practice while preserving global card mastery.

## Scope

- Slice 1: add the standalone policy module and path-level grammar-threshold metadata.
- Later slices: use the policy for active-path, standalone-set, and free-range card eligibility and completion.

## Constraints

Initial wave thresholds are `20, 50, 100, 180, 300`; path Markdown may override or cap them. Form families are shared policy, not per-path Markdown configuration.

## Acceptance criteria

- The policy is independently unit tested.
- Existing paths receive the default profile.
- Invalid path threshold metadata fails import preflight.
- Slice 1 does not change learner-visible progression.

## Status

Slice 1 implemented; later slices planned.
