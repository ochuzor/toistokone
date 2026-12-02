# Refine Partitive and Elative Verb-Pattern Guides

## Problem

The existing partitive- and elative-verb guides introduce useful patterns, but do not clearly contrast `sitä` and `siitä`. Their original examples also risk presenting context-dependent object choices as absolute verb rules.

## Desired behavior

Teach that Finnish verb government (*rektio*) selects the case pattern: `Rakastan sitä` and `Odotan sitä` contrast with `Pidän siitä` and `Puhun siitä`. Preserve the existing contextual, sentence-specific awareness-guide behavior.

## Scope

- Revise the existing `partitive-verbs` and `elative-verbs` guides.
- Use curated reliable registries: `rakastaa`, `odottaa`, `pelätä`; and `pitää`, `tykätä`, `nauttia`, `puhua`, `kiinnostua`.
- Explain the contrast and state that some object-case choices vary with meaning or completeness.
- Add regression coverage for the curated government-surface imports and matching behavior.

## Constraints

- Do not add a new guide, card type, schema, or frontend behavior.
- Do not teach `haluta`, `tarvita`, `ymmärtää`, or `tietää` as absolute partitive patterns.
- Continue to introduce these guides only from a matching score-3 contextual form sentence; retain `?` access afterwards.

## Acceptance criteria

- Matching contextual sentences expose the existing guide keys with the refined content.
- The revised verb registries produce Kaikki-verified trigger surfaces.
- Relevant pipeline and quiz tests pass.

## Status

Implemented.
