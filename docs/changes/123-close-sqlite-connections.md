# Close SQLite connections reliably

## Problem

Python's SQLite connection context manager commits or rolls back but does not
close the connection. Repeated backend and test operations therefore emit
`ResourceWarning` messages when garbage collection eventually closes them.

## Desired behavior

Every backend and test SQLite connection commits or rolls back as before, then
closes deterministically when its context ends.

## Scope

- Add a shared connection context manager.
- Use it for every backend and test connection.
- Add lifecycle tests and run the suite with `ResourceWarning` as an error.

## Constraints

- Do not change schemas, SQL queries, transaction semantics, or database paths.

## Acceptance criteria

- Successful work commits, errors roll back, and returned connections are closed.
- The backend test suite passes with `ResourceWarning` escalated to an error.

## Status

Implemented
