# Add guidance-engine foundation

## Problem

Automatic landmarks, grammar introductions, sentence-specific tips, and `?`
reminders were delivered by separate decisions in the quiz builder and
Practice UI. The growing system had no single precedence or extension policy.

## Desired behavior

Use one guidance bundle and delivery policy while preserving all current
learner-facing behavior.

## Scope

- Add a backend guidance policy for quiz cards and sentence reading breaks.
- Deliver ordered automatic candidates, on-demand help references, and
  landmark reminders in API payloads.
- Make Practice resolve and acknowledge that shared policy.

## Constraints

- Preserve existing Markdown content, progress tables, acknowledgement
  endpoints, and source-specific eligibility rules.
- Do not add word connections, new schedules, or new interludes in this slice.

## Acceptance criteria

- Landmarks precede form guides, which precede eligible awareness guides.
- Sentence notes remain on-demand only.
- Acknowledged guidance does not repeat in a loaded queue and remains
  available through existing reminder controls.

## Status

Implemented
