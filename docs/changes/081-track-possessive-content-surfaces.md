# Track possessive content surfaces

## Problem

Content Health still reports sentences such as *Taloni on pieni.* as untracked, even though *taloni* is a Kaikki-verified possessive form of dictionary word *talo* and already receives possessive-suffix guidance.

## Desired behavior

Treat imported possessive guide surfaces as recognised content in both the import report and Content Health view.

## Scope

- Add possessive surfaces to Content Health matching.
- Preserve exact surface matching.
- Do not create possessive quiz cards or alter queues, scores, or guides.

## Acceptance criteria

- Sentences containing verified possessive forms no longer appear as untracked.
- Similar unrecognised tokens remain untracked.
- Imperative recognition remains unchanged.

## Status

Implemented.
