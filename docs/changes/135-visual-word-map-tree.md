# Render a connected word-map tree

## Problem

The Practice word map presents authored connections as unrelated stacked cards,
which makes parent-to-child relationships difficult to see at a glance.

## Desired behavior

Keep the existing popup and navigation, but render the current word as a root
with visible branches to its direct children.

## Scope

- Replace the word-map child list with an accessible CSS branching tree.
- Clearly distinguish the root, child nodes, and navigable child nodes.
- Keep Back and close behavior unchanged.
- Extend the isolated browser fixture with a small authored word graph.

## Constraints

- Do not change the graph API, content schema, Markdown authoring format, or
  practice behavior.
- Decorative connector lines must not affect screen-reader navigation.

## Acceptance criteria

- A graph popup visibly connects a root to its direct children on desktop and
  narrow screens.
- Navigable children can be explored and Back returns to their parent.
- Closing the popup leaves the current quiz intact.

## Status

Implemented.
