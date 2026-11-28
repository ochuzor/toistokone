# Add present passive verb cards and grammar guide

## Problem

The pipeline rejects all passive forms, including the common affirmative
present passive used for impersonal statements and conversational “we.”

## Desired behavior

Generate one present passive card per eligible verb, introduce it after the
active verb stages, and teach its use with the established guide system.

## Scope

- Add `verb:present-passive` for single-word Kaikki forms tagged indicative,
  present, and passive.
- Add it after conditional plural as the final verb stage.
- Display a passive-specific prompt and label, and add a grammar guide.

## Constraints

Exclude negative, past, conditional, rare, possessive, and multi-word passive
forms. Preserve existing verb scoring, queue selection, and sentence behavior.

## Acceptance criteria

- *tehdä → tehdään* imports as a present passive card.
- The form unlocks only after the conditional-plural stage.
- The card displays a passive-specific label and guide metadata.
- Other passive categories remain excluded.

## Status

Implemented.
