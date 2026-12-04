# Support one-level sentence folders

## Problem

The content pipeline imports only direct-child sentence files, which makes it
hard to organize sentence sources by book, chapter, or topic.

## Desired behavior

Import `.txt` files directly under `sentences/` and one folder beneath it;
ignore deeper folders.

## Scope

- Discover and stably order direct and one-level-nested sentence files.
- Show relative paths in progress output and sentence parse diagnostics.
- Update documentation and add regression coverage.

## Constraints

- Do not change explicit input/output behavior of helper scripts.
- Preserve sentence parsing and duplicate consolidation.

## Acceptance criteria

- Nested sentence files import alongside direct files.
- Deeper nested files are ignored.
- The report file count and progress labels reflect the imported files.

## Status

Implemented
