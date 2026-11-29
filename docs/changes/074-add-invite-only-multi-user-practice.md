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

## Constraints

Course content stays shared and imports never modify learner progress.

## Status

In progress.
