# Add learning-path landmarks

## Problem

Practice currently presents useful cards and grammar tips, but it does not
introduce a learner to a course, learning path, or newly reached topic.

## Desired behavior

Use unobtrusive instructional cards as landmarks in an ongoing practice stream:
a welcome when a learner begins a path, followed by brief introductions for
learning sets.

## Proposed scope

- Add authorable Markdown files in `learning-landmarks/`, with stable IDs,
  a `path:<id>` or `set:<id>` target, summary, examples, and detail text.
- Persist which landmarks a learner has acknowledged independently of card
  progress.
- Show one unseen acknowledgement card before the next queued practice question
  (path before set), and preserve acknowledgement independently of card scores.
- Refresh a saved practice queue when active path/set context changes.

## Constraints

Do not change quiz selection, scores, mastery, or current learning-set behavior
until the path-activation model is agreed.

## Status

Implemented.
