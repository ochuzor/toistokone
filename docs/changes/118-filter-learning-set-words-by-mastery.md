# Filter learning-set words by mastery

## Problem

Large learning sets are difficult to review because their word list cannot be
narrowed to a particular mastery state.

## Desired behavior

Let learners filter a learning-set detail page by mastery state using the
existing progress icons. Keep the matching word count visible without exposing
internal numeric score values in the filter controls.

## Scope

- Add client-side All and per-mastery filters to the learning-set word list.
- Use accessible names and tooltips for icon-only mastery controls.
- Show the selected mastery label and matching count above the filtered list.

## Constraints

- Do not change stored progress, scoring, form progress, or learning-set
selection.
- Retain the existing icon meanings and list order.

## Acceptance criteria

- Each filter shows only matching words; All restores the full list.
- Filter controls show an icon and matching count, not score values `0`–`3`.
- Keyboard and assistive-technology users can identify each mastery filter.

## Status

Implemented
