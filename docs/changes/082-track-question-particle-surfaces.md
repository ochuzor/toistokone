# Track question-particle content surfaces

## Problem

Content Health reports sentences containing familiar question forms such as *haluatko*, *onko*, and *oliko* as untracked because the particle is attached to the known surface.

## Desired behavior

When the question-particle guide is present, recognise a token ending in `-ko` or `-kö` when removing that one terminal particle leaves a tracked single-word surface.

## Scope

- Apply the rule in the import report and Content Health view.
- Support punctuated and unpunctuated questions.
- Do not add quiz cards or change scores, queues, or guide behavior.

## Constraints

The rule intentionally accepts a small false-positive risk for ordinary words ending in `-ko/-kö` whose stem is tracked.

## Acceptance criteria

- *Haluatko* and *onko* are recognised when their stems are tracked.
- A question-particle token with an untracked stem remains untracked.
- The rule is inactive without the question-particle guide.

## Status

Implemented.
