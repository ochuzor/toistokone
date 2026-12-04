# Centralize generated reports

## Problem

Generated review reports are mixed with runtime databases, caches, and other
operational files under `data/` or source folders.

## Desired behavior

All generated human-readable reports and vocabulary review files are written to
one ignored root-level `reports/` folder.

## Scope

- Move pipeline import reports, Kaikki review outputs, and the default Tatoeba
  extraction audit to `reports/`.
- Keep databases, Kaikki caches, dictionary backups, and generated sentence
  source files in their existing locations.
- Update command messages, tests, and documentation.

## Constraints

- Existing ignored report files are not moved or deleted automatically.
- Future command runs create fresh reports in `reports/`.

## Acceptance criteria

- Normal, dry-run, and failed pipeline imports write `reports/import-report.md`.
- All Kaikki modes and the default Tatoeba audit write under `reports/`.
- Runtime data remains under `data/`.

## Status

Implemented
