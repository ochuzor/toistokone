# Add Oma Suomi 1 Chapter 2 Spoken-Finnish Landmark

## Problem

Chapter 2 introduces common spoken-Finnish patterns that cannot safely be
treated as global word-to-word mappings because their spoken surfaces also have
valid standard-Finnish meanings.

## Desired behavior

Introduce a one-time Chapter 2 learning landmark that explains context-based
uses of spoken pronouns, *me ollaan*, *kiitti*, and *sinkku*. Recognise
*kiitti* automatically in reading breaks after *kiitos* is mastered.

## Scope

- Add a learning-set landmark targeted at `oma-suomi-1-chapter-02`.
- Add the safe `kiitos → kiitti` recognition-only mapping.
- Document why ambiguous pronoun and passive-looking forms remain landmark
  material rather than automatic mappings.

## Constraints

The landmark creates no cards and does not change standard-Finnish quiz
answers. Ambiguous forms such as *ne*, *niiden*, and *ollaan* must not become
global automatic mappings.

## Acceptance criteria

- The pipeline accepts the corrected Chapter 2 set and its landmark.
- Chapter 2 introduces the landmark once and retains it through its help link.
- A reading break with *kiitti* can offer the existing spoken-Finnish guide
  after *kiitos* is mastered.
- No ambiguous Chapter 2 forms are added to `puhekieli/mappings.md`.

## Status

Implemented.
