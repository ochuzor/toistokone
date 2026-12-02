# Optimize Content Health Priority Work

## Problem

Content Health now persists its findings, but it still performs avoidable repeated work. During imports it recalculates the same word/form priority keys and sentence token priorities while constructing and sorting findings. At runtime, the admin endpoint loads every stored category even though the UI requests only one category at a time.

## Desired behavior

Preserve every finding, count, and learner-specific priority order while calculating each priority once per item. For the browser endpoint, load summary counts plus only the selected category's stored rows before applying the current user's focus/recent-practice ordering.

## Scope

- Reuse support counts while assessing path readiness.
- Calculate Content Health priority keys and labels once while building import findings.
- Add a category-focused stored-findings reader for the admin API, using the existing `(category, ordinal)` index and grouped database counts.
- Keep the public endpoint response and pagination behavior unchanged.
- Add regression tests for category-specific retrieval, summaries, and unchanged priority ordering.
- Update the backlog and technical documentation.

## Constraints

- Do not change Content Health definitions, findings, ordering rules, database schema, or learner-visible API data.
- Continue to derive priority from the requesting learner's focus words and recent practice.
- Do not add a background job or a new cache layer.

## Acceptance criteria

- Import analysis no longer repeats sentence tokenization or priority-key calculation for the same finding.
- The Content Health endpoint does not load unrelated categories for a category request.
- Existing endpoint responses and prioritization remain equivalent.
- Relevant backend tests pass.

## Status

Implemented.
