# Add `etsiä` Elative Location Guidance

## Problem

Learners can understand the elative as “from where?” but need help recognising
that *etsiä* can use it to name the place where something is sought.

## Desired behavior

After the core Elatiivi guide, show a contextual awareness guide on a mastered
elative sentence-cloze containing a recognised form of *etsiä*.

## Scope

- Add a Markdown-authored guide for `etsiä` and singular/plural elative cards.
- Use the existing Kaikki-derived verb-surface registry and guidance behavior.
- Explain the contrast between a sought source/place (*kaupungista*) and the
  location of the searching activity (*kaupungissa*).

## Constraints

- Do not add cards, scoring rules, schema changes, or sentence annotations.
- Do not generalise this first slice to `löytää`, `ostaa`, `hakea`, or other
  source-location verbs.

## Acceptance criteria

- The guide appears only after `nominal-elative` has been seen.
- A matching `etsiä` contextual elative cloze exposes the guide.
- An unrelated elative sentence does not.

## Status

Implemented.
