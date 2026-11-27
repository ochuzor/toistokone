# Complete inner-local grammar guides

## Problem

Inessiivi has a guide, but the other two forms introduced in the same
inner-local stage do not.

## Desired behavior

Give Elatiivi and Illatiivi the same first-encounter explanation, later help,
and detail page as Inessiivi, so learners can connect *missä?*, *mistä?*, and
*mihin?*.

## Scope

- Permit `nominal:elative` and `nominal:illative` grammar-guide targets.
- Add Markdown guides for both forms.
- Extend tests and documentation to cover the completed inner-local trio.

## Constraints

Reuse existing guide delivery and acknowledgement behavior. Do not change card
selection, scoring, mastery, or form unlocking.

## Acceptance criteria

- Both guides import successfully with the existing Inessiivi guide.
- Matching Elatiivi and Illatiivi quiz questions include guide metadata.
- Unsupported guide form targets still fail preflight validation.

## Status

Implemented.
