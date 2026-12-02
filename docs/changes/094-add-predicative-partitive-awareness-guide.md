# Add Predicative Partitive Awareness Guide

## Problem

The existing Partitiivi and Finnish-object guides do not explain why Finnish
uses base-form adjectives in *Auto on punainen* but partitive adjectives in
*Maito on punaista* or *On mahdollista oppia suomea*.

## Desired behavior

Introduce one awareness guide explaining the beginner-level contrast between a
particular whole thing and a substance, activity, or general situation after
*olla*.

## Scope

- Add an awareness guide triggered by singular `nominal:partitive` cards.
- Keep the existing Partitiivi form and Finnish-object guides unchanged.
- Explain `punainen / punaista`, `mahdollinen / mahdollista`, and
  `helppo / helppoa` without adding cards or form types.

## Constraints

The guide is introductory rather than an exhaustive account of Finnish
predicatives. Plural predicatives are outside this slice.

## Acceptance criteria

- Singular Partitiivi cards expose the existing form guide and this awareness
  guide in the established order.
- The guide introduces only once and remains available through help.
- Pipeline validation accepts the guide without new grammar form keys.

## Status

Implemented.
