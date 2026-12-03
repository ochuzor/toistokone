# Add sentence grammar notes

## Problem

Some curated example sentences need a short explanation of the exact grammar in
that sentence. General grammar guides alone cannot explain why a particular
choice such as *minkä* is used.

## Desired behavior

Markdown-authored notes attach to exact imported Finnish sentences. They appear
through the existing `?` help control in reading breaks and score-3 contextual
sentence-cloze cards, but only after the learner has acknowledged the linked
grammar guide.

## Scope

- Import and validate direct-child `sentence-notes/*.md` files.
- Store notes with their source sentence and parent grammar guide in the
  regenerated content database.
- Return eligible notes in contextual sentence payloads and render them in the
  existing help dialog.
- Add initial notes for total-object questions and *minkä takia*, plus an early
  genitive-postpositions awareness guide.

## Constraints

- Match exact sentence text only; do not infer notes from arbitrary sentences.
- Notes do not change card selection, scoring, or guide acknowledgement.
- The import pipeline must continue to leave user progress unchanged.

## Acceptance criteria

- Invalid note IDs, unknown guides, and source sentences missing from imported
  content fail preflight validation.
- A note is visible only after its parent guide is seen by the current user.
- One help control handles both ordinary contextual guides and sentence notes.

## Status

Implemented
