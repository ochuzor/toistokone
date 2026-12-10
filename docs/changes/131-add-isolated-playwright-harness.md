# Add an isolated Playwright harness

## Problem

Browser checks against the ordinary local app can affect a learner's live
progress and leave development servers running.

## Desired behavior

Provide a repeatable, disposable browser environment with a known account and
practice fixture that uses neither the real content nor user database.

## Scope

- Add a generated temporary fixture and `start`, `status`, and `stop` script.
- Run it on dedicated ports with a configurable Vite proxy target.
- Document the safe workflow for Playwright MCP checks.

## Constraints

- Do not change normal `npm run dev` behavior.
- Never kill unrelated processes or touch real practice data.
- Keep automated Playwright suites out of this slice.

## Acceptance criteria

- The fixture has a known test account and a contextual cloze card.
- The harness starts only when its ports are free and can be safely stopped.
- Playwright can sign in and answer a card in a separate browser context.

## Status

Implemented
