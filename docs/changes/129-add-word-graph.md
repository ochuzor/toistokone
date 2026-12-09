# Add an authored word graph

## Problem

Learners need a visual way to explore manually chosen relationships between
base words and deeper forms without adding scoring, quizzes, or interruptions.

## Desired behavior

An optional graph icon appears on a Practice card when its exact Finnish
surface has authored outgoing connections. The learner can explore one graph
node at a time and return to the unchanged quiz.

## Scope

- Parse an acyclic root-level `word-graph.md`.
- Store graph edges in content SQLite and expose read-only node lookup.
- Add Practice graph overlay navigation and dictionary meanings for exact
  dictionary nodes only.

## Constraints

- Graph nodes may be arbitrary authored text and are always visible.
- Graphs do not affect mastery, quiz selection, guidance, or progress.
- Reject malformed, duplicate, self-referential, and cyclic relationships.

## Acceptance criteria

- `auto - autossa` and `autossa - autossani` create navigable node views.
- A child shows dictionary meanings only when it is an exact dictionary entry.
- Closing the map preserves the current practice card and answer state.

## Status

Implemented
