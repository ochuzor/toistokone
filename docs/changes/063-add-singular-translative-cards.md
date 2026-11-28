# Add singular Translatiivi cards and grammar guide

## Problem

The pipeline recognizes Kaikki translative forms but does not generate cards
for them, despite the form being common for changes, results, and roles.

## Desired behavior

Generate singular Translatiivi cards and teach the form through the existing
first-encounter guide, later help, and detail page.

## Scope

- Generate `nominal:translative` cards labelled `Translatiivi (miksi?)`.
- Introduce them after Essiivi and before plural genitive/partitive cards.
- Add the English cue, Markdown guide, validation support, tests, and docs.

## Constraints

Support singular Translatiivi only. Preserve card selection, scoring, queues,
and all existing nominal profiles.

## Acceptance criteria

- Eligible Kaikki forms such as *taloksi* import as Translatiivi cards.
- Translatiivi unlocks after Essiivi; plural genitive/partitive remain locked
  until it is mastered.
- Translatiivi questions include the English cue and grammar-guide metadata.

## Status

Implemented.
