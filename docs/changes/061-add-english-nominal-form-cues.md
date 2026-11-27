# Add English nominal-form cues

## Problem

Nominal prompts show a Finnish question word such as *mistä?* or *mihin?*, but
learners may not yet recall its English meaning.

## Desired behavior

Show a concise English semantic cue after the existing Finnish cue, for example
*mistä? (from where? / out of)*, across singular and plural nominal prompts.

## Scope

- Derive English cues in the frontend from stable nominal `target_form` keys.
- Keep stored prompt labels, content imports, queues, and verb prompts unchanged.
- Document the bilingual prompt behavior.

## Constraints

Unknown future nominal slots must retain their existing Finnish-only display.

## Acceptance criteria

- Inner- and outer-local prompts show the Finnish cue followed by its English
  semantic aid.
- Singular and plural nominal cards use the same cue mapping where applicable.
- Existing saved queues remain usable without a content import.

## Status

Implemented.
