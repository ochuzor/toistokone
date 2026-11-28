# Support multiple grammar guides per card

## Problem

The practice interface assumes that a form can have only one grammar guide.
Upcoming awareness-only notes may apply alongside a form-specific guide, but a
card must retain one calm, discoverable help control.

## Desired behavior

A card may expose several guides through one `?` control. A single guide opens
directly; several guides open a chooser. Automatic teaching introduces no more
than one unseen guide before a question.

## Scope

- Allow multiple valid Markdown guides to target the same supported form.
- Return ordered guide lists in quiz questions.
- Add the single-guide dialog and multi-guide chooser behavior.
- Invalidate persisted practice queues using the former one-guide response
  shape.

## Constraints

Do not add awareness-only guide content, cards, scores, or quiz-selection
changes. Existing guide detail pages and acknowledgement behavior remain.

## Acceptance criteria

- One-form guides retain their current help experience.
- Two guides for a form are delivered in a stable order and reachable through
  one `?` control.
- Reading one automatic guide does not place another before the same question.

## Status

Implemented.
