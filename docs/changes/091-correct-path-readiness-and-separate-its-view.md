# Correct Path Readiness and Separate Its View

## Problem

Path readiness accidentally evaluated learning-set IDs as vocabulary, producing
misleading warnings. Its UI also appeared below global Content Health findings.

## Desired behavior

Evaluate each path's actual unique member words and show readiness in a
dedicated Content Health tab.

## Scope

- Expand path set membership before readiness analysis.
- Load readiness only after its tab is selected.

## Acceptance criteria

- Reports never list learning-set IDs as words.
- Reachable grammar families reflect real path vocabulary.
- Path readiness is directly accessible without scrolling global findings.

## Status

Implemented.
