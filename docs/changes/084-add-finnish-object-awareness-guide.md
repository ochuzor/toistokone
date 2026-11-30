# Add Finnish object awareness guide

## Problem

Learners can practise Genetiivi, Partitiivi, nominative plural, and personal-pronoun accusatives, but the app does not explain how these forms connect when a verb has an object.

## Desired behavior

Introduce one concise awareness guide that explains partitive versus total-object patterns and pronoun accusatives on the relevant existing form cards.

## Scope

- Add a Markdown awareness guide with examples and detailed explanation.
- Permit the needed existing object-form card keys as awareness-guide triggers.
- Do not add a new quiz type, sentence parser, or scoring behavior.

## Constraints

Present the patterns as introductory guidance rather than an exhaustive object-case rule.

## Acceptance criteria

- The guide imports and attaches to its declared existing form cards.
- The guide appears once automatically, then remains available through `?` help.
- Unsupported trigger keys remain rejected by pipeline validation.

## Status

Implemented.
