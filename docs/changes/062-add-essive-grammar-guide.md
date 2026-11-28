# Add an Essiivi grammar guide

## Problem

Essiivi cards already teach forms such as *lapsena*, but learners receive no
first-encounter explanation or later in-practice reminder.

## Desired behavior

Give singular Essiivi cards the established grammar-guide interstitial, help,
and detail page, explaining its temporary-role, state, and time uses.

## Scope

- Permit `nominal:essive` as a grammar-guide target.
- Add an Essiivi Markdown guide with Finnish-English examples, including
  *lapsena*.
- Extend import and quiz-guide regression coverage and document the supported
  target.

## Constraints

Reuse existing guide delivery and acknowledgement behavior. Do not change
Essiivi card generation, form staging, scoring, or mastery.

## Acceptance criteria

- The Essiivi guide passes import validation and is stored in content SQLite.
- Eligible Essiivi questions include its guide metadata.
- The guide explains that grammatical **minä?** is distinct from the pronoun
  *minä*.

## Status

Implemented.
