# Add Familiarity-Unlocked Finnish Passages

## Problem

Short translated sentence breaks provide useful reinforcement, but related Finnish text is needed for occasional longer reading practice.

## Desired behavior

Import Finnish-only Markdown passages. After a random 20–25 completed quiz cards, show an eligible passage immediately. A passage is eligible when at least 75% of its distinct tokens have a current score of at least 1 and it contains no more than three unfamiliar tokens. Prefer unread passages, then least recently read passages. If none is eligible, show the normal sentence break instead.

## Scope

- Parse and validate direct-child and one-level-nested `passages/*.md` files with a stable ID, title, Finnish paragraphs, and optional `##` subheadings attached to their following paragraphs; ignore deeper folders.
- Store passages and token indexes in the regenerated content database.
- Track completed passage reads per user in the user database.
- Add a discriminated reading-break response, a passage-read endpoint, and persisted 20–25-card practice scheduling.
- Render Finnish-only passage breaks with a short reading prompt and **Next**.

## Constraints

- Keep existing translated sentence breaks at their independent random 3–10-card cadence.
- A passage or its sentence fallback resets both break schedules so reading breaks do not cluster.
- Do not add translations, audio, token highlights, or comprehension questions.
- The import pipeline must not modify user progress.

## Acceptance criteria

- Refresh preserves an active passage and its scheduling state.
- Passage subheadings render directly above their associated paragraphs.
- Passage selection uses exact single-token vocabulary/form cards at score 1–3.
- Completing a passage records its per-user read time without affecting card scores.
- Missing eligible passages fall back to the existing sentence break.

## Status

Implemented
