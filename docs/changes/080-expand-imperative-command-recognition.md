# Expand imperative command recognition

## Problem

Content health reports sentences containing common commands such as *odota*, *ole*, and *tule* as untracked because commands have no dedicated quiz cards. The imperative guide also only recognises a small manually maintained verb list.

## Desired behavior

Recognise Kaikki-verified affirmative second-person singular and plural imperative forms for every dictionary verb. Show the existing awareness guide in matching contextual sentences, and treat those forms as tracked by content health.

## Scope

- Extend the Kaikki index and imperative guide surface import.
- Include recognised command forms in the import report and Content Health view.
- Do not add imperative cards, scores, negative imperatives, or other ungenerated forms.

## Acceptance criteria

- Commands such as *ole*, *olkaa*, *odota*, and *tule* are recognised when their base verbs are in the dictionary.
- Their matching sentences no longer appear under untracked content.
- Unrelated ungenerated forms remain untracked.

## Status

Implemented.
