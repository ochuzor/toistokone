# Add Learning-Path Completion Transitions

## Problem

Completed learning paths show only a generic completed state. Learners cannot
see what the path covered, what remains for reinforcement, or an intentional
next path.

## Desired behavior

An optional Markdown-defined successor lets a completed path offer the next
course. Its persistent completion recap reports score-2 base and introduced
form progress plus covered grammar families, while making clear that remaining
cards are reinforcement rather than a blocker.

## Scope

- Add optional, validated `next-path` metadata to learning-path Markdown.
- Expose completion summaries and successor details through existing path APIs.
- Show the recap and explicit successor action on Home and path details.

## Constraints

Keep completion thresholds, scoring, queue selection, and global mastery
unchanged. Completion remains live progress, and the active path changes only
when the learner explicitly chooses it.

## Acceptance criteria

- Unknown, self-referencing, and cyclic successors fail pipeline preflight.
- Completed paths show covered progress and remaining reinforcement.
- An incomplete configured successor can be started from Home or path details.
- Paths without a successor retain a clear route to other paths or free practice.

## Status

Implemented.
