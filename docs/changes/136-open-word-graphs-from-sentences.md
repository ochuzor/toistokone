# Open word graphs from sentence breaks

## Problem

Authored word maps can be opened from quiz cards, but not when learners meet
the same source word or phrase during a contextual reading break.

## Desired behavior

An authored single-word or multi-word graph source in a reading sentence is
subtly clickable. It opens the existing Word Map and closing it returns the
learner to the unchanged reading break.

## Scope

- Return sentence text as ordered plain and graph-linked segments.
- Match graph sources case-insensitively at whole-word boundaries, preferring
  the longest overlapping source.
- Reuse the existing Word Map overlay and navigation from both sentence and
  quiz-card entry points; mount the shared dialog outside their separate
  render branches.
- Invalidate stale saved reading breaks that lack graph segments.

## Constraints

- Only explicitly authored graph sources are interactive.
- Do not change scoring, sentence selection, guidance, or reading-break
  cadence.
- Preserve punctuation and original sentence casing.

## Acceptance criteria

- A matching source word and phrase open their Word Maps from a reading break.
- Embedded lookalikes do not become links.
- Closing a map preserves the sentence break and its Next action.

## Status

Implemented.
