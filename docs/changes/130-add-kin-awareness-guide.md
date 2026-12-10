# Add a `-kin` awareness guide

## Problem

Common emphasis particles are useful to recognise in context but do not merit
dedicated form cards or broad suffix-based guessing.

## Desired behavior

Introduce `-kin` once in a matching contextual sentence, then keep it under
the existing `?` control. Match only curated exact token surfaces.

## Scope

- Add a Markdown-authored sentence-surface awareness-guide capability.
- Add the affirmative `-kin` guide and its initial curated surfaces.
- Deliver matching guidance in score-3 clozes and reading breaks.

## Constraints

- Do not change scoring, selection, or ordinary grammar prompts.
- Do not use broad suffix matching; `jokin` must not trigger the guide.
- Defer negative `-kaan/-kään` to a later slice.

## Acceptance criteria

- `vieläkin` activates the guide in contextual content.
- The guide introduces once, then remains available via `?`.
- Only approved exact surfaces trigger it.

## Status

Implemented
