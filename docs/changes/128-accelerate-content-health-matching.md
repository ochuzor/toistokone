# Accelerate Content Health multiword matching

## Problem

Content Health tested every multiword form against every imported sentence with
an exact-match regex, making imports slow as sentence and verb-form counts grew.

## Desired behavior

Keep exact whole-surface matching and all Content Health findings unchanged,
while avoiding impossible sentence comparisons.

## Scope

- Use the existing token-to-sentence support index to prefilter multiword-form
  candidates before exact matching.
- Cover the prefilter with a regression test and document the index behavior.

## Constraints

- Token matching is only a prefilter; the existing exact matcher remains the
  authority for a supported multiword surface.
- No schema, API, report-format, or user-facing behavior changes.

## Acceptance criteria

- A multiword surface reaches exact matching only in sentences containing all
  of its tokens.
- Exact phrase support results remain unchanged.
- Content Health and path readiness reuse the optimized shared index.

## Status

Implemented
