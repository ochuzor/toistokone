# Document current new-card selection

## Problem

Batch-selection behavior is described across several documents, and the PRD and
technical specification incorrectly say that word forms are not
frequency-prioritized.

## Desired behavior

Provide one accurate explanation of current score-0 eligibility, admission, and
ranking behavior without changing the learning engine.

## Scope

- Align the PRD, technical specification, and README.
- Explain journey eligibility, quotas, score-0 fallback, vocabulary/form
ranking, and the difference between availability and admission.

## Constraints

- Do not change selection, queues, scoring, or learner data.
- Record reserved introduction slots and availability aging as future work.

## Acceptance criteria

- No current document says that forms are not frequency-prioritized.
- The technical specification describes the implemented score-0 ranking rules.
- The README gives maintainers a concise entry point to the detailed algorithm.

## Status

Implemented
