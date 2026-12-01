# Reframe Curriculum Progress

## Problem

Global mastery compares learners against every imported dictionary word and
generated form. This makes a large morphology library look like a required
checklist. Learning-set and path details likewise expose form cards that their
curriculum has not introduced.

## Desired behavior

Home reports current practice activity rather than global completion. Learning
sets and paths report only form cards introduced by their own curriculum.

## Scope

- Replace Home mastery totals with today’s activity and streak summary.
- Count a form only after its family is open and its base word reaches score 3.
- Apply the introduced-form definition to standalone-set and sequential
  path-detail reports.
- Show an explicit empty state when no form cards have been introduced.

## Constraints

Do not change journey eligibility, scoring, queue selection, grammar-wave
thresholds, or path-completion rules.

## Acceptance criteria

- Home has no global dictionary or generated-form denominator.
- Set and path form metrics exclude locked families and unmastered base words.
- Inactive set/path pages calculate their own curriculum progress from current
  learner scores.

## Status

Implemented.
