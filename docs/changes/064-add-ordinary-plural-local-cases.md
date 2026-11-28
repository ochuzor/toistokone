# Add ordinary plural local cases and grammar guides

## Problem

Only pronoun templates receive plural local-case cards. Ordinary eligible words
can practise plural genitive and partitive, but not forms such as *taloissa*.

## Desired behavior

Generate ordinary plural inner and outer local-case cards, stage them after
plural genitive/partitive, and introduce each with a plural-specific guide.

## Scope

- Add plural inessive, elative, illative, adessive, ablative, and allative
  slots in the ordinary nominal profile.
- Limit them to nouns, adjectives, pronouns/determiners, and numerals.
- Add separate plural inner- and outer-local stages and six Markdown guides.

## Constraints

Keep plural pronoun-template profiles separate. Do not change scoring, queue
selection, or existing singular and pronoun form behavior.

## Acceptance criteria

- Eligible words generate cards such as *taloissa* and *taloille*.
- Excluded POS types do not receive ordinary plural local cards.
- Plural inner local cards follow plural genitive/partitive; plural outer local
  cards follow the plural inner stage.
- Matching cards expose their plural-specific guide metadata.

## Status

Implemented.
