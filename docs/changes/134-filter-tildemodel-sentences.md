# Filter TildeMODEL sentences

## Problem

The OPUS TildeMODEL Finnish–English corpus contains millions of largely formal
EU, legal, technical, and administrative pairs. Its raw converted form is too
large and inconsistent for direct practice import.

## Desired behavior

Keep the raw conversion separate from Tatoeba, then provide a dedicated filter
that selects short, complete, common-vocabulary Finnish sentences and reports
why the rest were rejected.

## Scope

- Add a standalone `backend.tildemodel_filter` command.
- Apply stricter structural, length, and frequency checks than Tatoeba.
- Deduplicate accepted Finnish sentences while retaining distinct translations.
- Produce a separate import-ready output and Markdown report.

## Constraints

- Do not change the Tatoeba extractor or its outputs.
- Do not import the raw corpus automatically.
- Preserve the raw OPUS download and converted source as ignored local data.

## Acceptance criteria

- The filter creates `sentences/tildemodel-simple.txt` without overwriting it
  unless `--force` is provided.
- It rejects obvious metadata, numerical, and technical fragments.
- It has automated coverage for filtering, deduplication, and overwrite safety.

## Status

Implemented.
