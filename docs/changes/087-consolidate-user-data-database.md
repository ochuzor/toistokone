# Consolidate user data in SQLite

**Status:** Implemented

## Problem

Accounts, sessions, and learner progress were split across `accounts.sqlite`,
`progress.sqlite`, and one progress database per later user. This made backups
and operations unnecessarily complex.

## Desired behavior

Use a fresh, ignored `data/users.sqlite` for accounts, sessions, and all
learner-scoped state. Each learner must see only their own progress, queues,
focus requests, selections, and guide state. Course content remains separate
in `data/content.sqlite` and imports never modify user data.

## Scope

- Add a user scope to persistent learner state and query content through
  request-local user-filtered views.
- Configure SQLite WAL mode and a five-second busy timeout.
- Replace runtime configuration with `USER_DB_PATH`.
- Update account CLI, backup script, README, and technical specification.
- Leave legacy account/progress files untouched and unused; no migration.

## Constraints

No content pipeline writes to the user database. This remains SQLite-sized for
a small, occasional-use class rather than a high-write deployment.

## Acceptance criteria

- A fresh startup creates and uses only `users.sqlite` for mutable user data.
- Two users cannot read or change each other's learner state.
- Content imports leave `users.sqlite` unchanged.
- Backups include `users.sqlite` and `content.sqlite`.
