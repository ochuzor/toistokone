# Add puhekieli awareness guidance

## Problem

Reading material can contain common spoken Finnish forms even though practice
cards intentionally use standard Finnish. Learners need a concise explanation
instead of treating those forms as unknown or new quiz targets.

## Desired behavior

When a selected reading-break sentence contains a mapped spoken form whose
standard counterpart has been mastered, show the puhekieli guide once before
the sentences. Later occurrences expose the guide through a sentence-level
help control. Mapped spoken forms count as tracked in Content Health.

## Scope

- Add an editable `puhekieli/mappings.md` table of standard-to-spoken
  single-word mappings.
- Import mappings and the spoken-Finnish awareness guide into the content DB.
- Associate eligible reading-break sentences with the guide without creating
  cards, changing scores, or accepting spoken forms as quiz answers.

## Constraints

Mappings must point to an imported vocabulary or generated form surface.
Guidance is recognition-only and is shown only with a selected reading break.

## Acceptance criteria

- Malformed or duplicate mapping rows fail the pipeline clearly.
- A matching sentence is treated as tracked by Content Health.
- First and later reading-break encounters provide the intended guide UX.
- Standard Finnish remains the only form tested by quiz cards.

## Status

Implemented.
