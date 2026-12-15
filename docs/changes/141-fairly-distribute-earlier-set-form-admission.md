# Fairly distribute earlier-set form admission

## Problem

The earlier-set form slot selected the oldest overdue form globally. An older
set could therefore monopolize the slot, leaving newer released sets with very
few admitted forms.

## Desired behavior

Choose the earlier released set with the lowest share of currently eligible
forms admitted to practice. Then select that set's oldest overdue form. This
keeps older material moving without allowing it to starve later released sets.

## Scope

- Associate active-path form candidates with their earlier learning sets.
- Calculate admission coverage from currently eligible form candidates.
- Use that coverage before form-level overdue ordering.
- Add regression coverage and update scheduling documentation.

## Constraints

Do not alter the current-set form slot, form prerequisites, review quotas, or
the form-admission cadence.

## Acceptance criteria

- A less-admitted earlier set is chosen ahead of an older, better-admitted set.
- Within the chosen set, its oldest overdue form is selected.
- Current-set form admission remains unchanged.

## Status

Superseded by `142-path-wide-form-admission.md`.
