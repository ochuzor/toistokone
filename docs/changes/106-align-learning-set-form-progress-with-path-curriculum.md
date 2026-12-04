# Align learning-set form progress with path curriculum

## Problem

Learning-set pages calculate form progress with the standalone-set gate even
when the learner is progressing through an active learning path. This can show
no introduced form cards despite completed path-eligible forms.

## Desired behavior

For a set in the active learning path, show forms introduced by that path's
released sets and current grammar frontier. Future locked sets show no forms.
Standalone-set behavior remains unchanged.

## Scope

- Use one curriculum-context calculation for learning-set summaries and detail
  pages.
- Add regression coverage for path-introduced and locked-set form cards.

## Constraints

- Do not change quiz selection, progression thresholds, or stored mastery.

## Acceptance criteria

- A mastered path-eligible form such as `mikä → minkä` appears in its set.
- Unreleased path sets still report no introduced forms.
- Standalone-set form gating is unchanged.

## Status

Implemented
