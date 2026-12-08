# Generate unlockable reading paths

## Problem

Finnish texts can contain a coherent vocabulary journey, but turning one into
learning sets, a learning path, and a later reading reward is manual work.

## Desired behavior

Generate source-owned learning-path artifacts from Markdown reading texts,
review missing vocabulary before generation, rate the text 1–3, and permanently
unlock it once 70% of its base words reach score 2.

## Scope

- Add a source-text generator and generated-content import discovery.
- Add a Reading library with locked and unlocked generated texts.
- Replace only a source's generated artifacts on a successful rerun.

## Acceptance criteria

- Missing or ambiguous vocabulary produces a report without replacing output.
- Successful generation creates 30-word sets, a path, and a linked reading text.
- The text remains unlocked after its learner first reaches 70% base mastery.

## Status

Implemented
