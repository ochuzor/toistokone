# Deduplicate dictionary entries

## Problem

Recent dictionary additions repeated existing Finnish headwords. The import
pipeline keeps only the first occurrence, so later meanings are ignored.

## Desired behavior

A one-time command consolidates repeated exact headwords into their first
entry, retaining every distinct slash-separated English meaning in first-seen
order.

## Scope

- Validate the complete dictionary before modifying it.
- Create an ignored backup before rewriting the file.
- Keep comments, blank lines, headword spelling, capitalization, and
  first-entry order intact.

## Constraints

This does not change normal pipeline duplicate handling or infer whether
similar-but-different English glosses have the same meaning.

## Acceptance criteria

- The resulting dictionary has one line per exact headword.
- Later duplicate entries contribute new meanings without repeating exact ones.
- Malformed input is rejected without rewriting the dictionary.
- An original-file backup exists after an applied cleanup.

## Status

Implemented.
