# Add a word-targeted `vuosi` time-expression guide

## Problem

The existing Essiivi and Inessiivi guides correctly explain their general uses,
but they cannot explain the important time-expression contrast between *vuonna*
and *vuodessa* without showing that lesson on unrelated words.

## Desired behavior

Introduce a focused guide only on *vuosi* Essiivi and Inessiivi cards. It
explains that *vuonna* locates an event in a particular year, while *vuodessa*
describes a period, rate, or frequency. The guide waits until the general case
introductions have been read and remains available through `?` afterwards.

## Scope

- Add validated `words` metadata for awareness grammar guides.
- Store guide-to-dictionary-word associations in content SQLite and filter quiz
  guide metadata by the card's base word.
- Apply guide prerequisites consistently to form-triggered awareness guides.
- Add the Markdown guide and authoring documentation.

## Constraints

- Preserve existing form-card generation, scoring, and generic grammar guides.
- Target words must be exact `dictionary.txt` entries.

## Acceptance criteria

- The guide appears only for *vuosi* Essiivi or Inessiivi cards after both
  generic case guides are acknowledged.
- It is not returned for another word's Essiivi or Inessiivi card.
- The pipeline rejects an unknown or repeated target word.

## Status

Implemented
