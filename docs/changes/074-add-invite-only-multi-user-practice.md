# Add invite-only multi-user practice

## Problem

The app currently stores every learner’s state in one progress database.

## Desired behavior

Classmates sign in with admin-created accounts and receive independent progress while sharing course content.

## Scope

- Password accounts and HTTP-only sessions.
- Separate progress database per learner; the existing progress database remains the first account's store.
- Login/logout UI and an admin account CLI.
- Clear a learner's browser-persisted practice queue when they sign out.
- Server-issued quiz questions: retain correct-answer data in the learner's progress database for 24 hours, and return it only after answer submission.

## Constraints

Course content stays shared and imports never modify learner progress. A browser may retain an unanswered queue only while its server-issued questions remain valid.

## Acceptance criteria

- Accounts cannot read or change another learner's progress.
- The batch payload never exposes a correct option ID.
- The server grades a selected option only against an unexpired question it issued to that learner.
- A submitted answer receives the correct option ID solely for immediate feedback.
- Logout clears browser queue state and outstanding server-issued questions.

## Status

Implemented.
