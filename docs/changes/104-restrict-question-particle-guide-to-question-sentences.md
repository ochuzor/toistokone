# Restrict question-particle guidance to question sentences

## Problem

The `-ko/-kö` awareness guide is attached to every present-singular verb card,
including ordinary statements with no question particle.

## Desired behavior

Show the guide only when a contextual cloze sentence contains a recognised
`-ko` or `-kö` surface whose stem is a tracked vocabulary word or generated
form.

## Scope

- Add `question-particle` to supported sentence-trigger metadata.
- Store the trigger in the generated content database and match it during
  contextual score-3 quiz generation.
- Change the existing guide from broad form triggers to this sentence trigger.

## Constraints

- Do not add question-particle cards or alter scores, queues, Kaikki form
  extraction, Content Health detection, or sentence-break behavior.
- A token ending in `-ko/-kö` with an unknown stem does not trigger the guide.

## Acceptance criteria

- Statement cards such as `Tavallisesti olen koulussa...` have no question-particle guide.
- A contextual card with `Oletko talossa?` includes the guide.
- Existing grammar-guide behavior remains intact.

## Status

Implemented
