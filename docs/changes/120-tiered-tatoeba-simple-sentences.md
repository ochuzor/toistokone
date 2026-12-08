# Tiered Tatoeba simple-sentence extraction

**Status:** Completed

## Problem

The previous Tatoeba filter allowed short sentences with up to two forms beyond
the top 10,000 frequency ranks. Its output still included material too complex
for gradual beginner practice.

## Desired behavior

Produce three stricter, mutually exclusive, import-ready sentence tiers from
the local Tatoeba source: very simple, simple, and later.

## Scope

- Read `frequency/fi_50k.txt` and `tatoeba/finn-eng.txt` by default.
- Write the three tier files under `sentences/` and a consolidated report under
  `reports/`.
- Apply the approved 6/3,000, 8/8,000, and 10/10,000 token/frequency limits;
  reject missing frequency forms.
- Preserve duplicate Finnish-sentence and translation consolidation.
- Retain the old one-output extractor behind an explicit option.

## Constraints

- Keep extraction separate from the normal content import pipeline.
- Refuse to overwrite any tier output or report without `--force`.
- Do not modify existing sentence, content, or progress data during extraction.

## Acceptance criteria

- Each accepted sentence belongs to exactly one tier.
- Boundary ranks and token counts are covered by automated tests.
- All three outputs can be imported together by the normal pipeline.
- README documents the new default inputs, outputs, limits, and legacy mode.
