# Add word-connection exposure interludes

## Problem

The app teaches words and forms well, but related derivational patterns such as
`raha → rahaton` are easy to miss without a low-pressure reminder.

## Desired behavior

Occasionally offer an optional exposure card showing curated relationships and
their dictionary translations once its source word is mastered. It must not
affect mastery, quiz selection, or learning-path progression.

## Scope

- Import and validate Markdown word-connection groups.
- Store them in the content database and keep per-user exposure history.
- Offer the least-recently prompted eligible group after 20 normal answers.
- Show only lines whose source word has score 3.

## Constraints

- Both sides of each relationship must be exact dictionary headwords.
- Related words need not be in the active learning path or set.
- Showing or declining an invitation spaces the same group by 20 answers.

## Acceptance criteria

- The user can view an optional connection interlude and resume the unchanged queue.
- It displays related-word translations without creating cards or changing scores.
- Pipeline validation rejects malformed groups and unknown dictionary words.
- Exposure selection and spacing are covered by automated tests.

## Status

Implemented
