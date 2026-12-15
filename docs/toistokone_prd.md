# Product Requirements Document — ToistoKone

**Status:** Draft 1.0  
**Product:** ToistoKone — Repetition Machine (local-first Finnish vocabulary and word-form practice app)  
**Priority:** Working MVP as quickly as possible for practice between Finnish classes

## 1. Purpose and scope

Build a small browser-based app for intensive Finnish vocabulary memorization followed by contextual practice of inflected forms. The learner already knows Finnish grammar, so the app does not teach grammatical rules or case names. Version 1 runs on a single local computer; deployment and AI-generated content are deferred.

## 2. User experience

### Home (`/`)

- Show today’s answers, accuracy, newly mastered cards, practice streak, and a
  14-day activity trend. Home does not compare learners against all imported
  vocabulary or generated forms.
- Provide a **Start Practicing** button linking to `/practice`.
- Provide a **Word recommendations** link to `/recommendations`.
- Returning home must not discard the active quiz queue.

### Recommendations (`/recommendations`)

- Show up to 20 suggested Finnish surface forms for manual review.
- Suggest only frequency-list words of at least three characters that occur in
  imported sentences beside an existing vocabulary/form family; exclude
  existing base words and declared forms.
- Rank primarily by global frequency, then by contextual breadth and
  occurrences. Show frequency rank, related-vocabulary count, and up to two
  Finnish-English examples.
- Adding a suggestion remains a manual edit to `dictionary.txt` followed by a
  content import. Do not infer lemmas, translations, or word-form trees.

### Practice (`/practice`)

- Show one question at a time, a queue progress bar at the top, and a mastery indicator.
- Mastery icons: empty circle (0), quarter-filled circle (1), half-filled circle (2), and circle with check mark (3).
- Answers are selected by clicking/tapping; no keyboard shortcuts are required.
- Immediately after selection, grade the answer, highlight the correct choice, update the card score and icon, and show a **Reset mastery** control.
- Advance only when the learner clicks **Next**; remove the answered question from the queue at that point.
- After a random 3–10 completed quiz cards, show a reading break with up to five
  Finnish sentences and their English translations. A single **Next** returns
  to quiz practice without changing any scores.
- Reading-break sentences are selected with weighted randomness from sentences
  containing one of the 30 most recently practised mastered card surfaces,
  including mastered word forms. Short sentences with more mastered word
  families are favored. One or two known-but-unmastered families are allowed;
  three or more are strongly deprioritized. Tokens outside tracked families are
  neutral.
- No session-completion screen is required. The learner can stop and return whenever desired.
- The first encounter with a guided grammar form shows a brief instructional
  card before the queued question. Continuing records that the guide was read
  and reveals that same question; later cards expose the guide through a small
  help control and a full-detail page. Guide acknowledgement never changes a
  card's score, attempts, unlock status, or queue selection.

### Content health (`/content-health`)

- Show a read-only audit of current content: dictionary entries without generated
  grammar forms, base words without sentence support, form cards with fewer than
  two supporting sentences, and imported sentences without tracked vocabulary or
  forms.
- Show summary counts and category-specific findings in batches. The import
  report contains the complete audit. Order findings by focus requests, recent
  practice, frequency, and sentence simplicity, with a short priority reason.

## 3. Card types

### Vocabulary cards

- Prompt: Finnish base word, with no hint.
- Answers: one correct English meaning group plus up to three randomly chosen distractor groups from other vocabulary entries, in randomized order. Displayed option texts are unique, even when different Finnish entries share a translation.
- Each answer group displays all its English meanings together (e.g., `house / home`).
- A vocabulary card achieving score 3 begins unlocking its associated word-form cards in stages.
- A capitalized dictionary word whose supplied English meanings are all exactly
  the same spelling (for example, `Helsinki - Helsinki`) is forms-only: it has
  no vocabulary meaning card, does not affect vocabulary totals, and begins
  form practice from its first usable stage immediately.

### Word-form cards

- Kaikki generates labelled grammar cards for applicable dictionary words: configured nominal forms, comparative and superlative adjective forms, six active affirmative present-indicative, past-indicative, and conditional verb forms, and one affirmative present passive form. Form families are introduced by the learning journey frontier; their answer options include compatible forms from the same profile. Singular nominative is practised by the vocabulary meaning card and has no separate form card.
- Form cards unlock after their base vocabulary card reaches score 3, except
  forms-only entries, whose form cards are eligible immediately.
- Prompt: score-0–2 cards use the base word plus its grammar cue, for example `talo — Inessiivi (missä?)` or `tehdä — hän ____`. Nominal prompts retain their Finnish question word and add a concise English semantic cue, such as `mistä? (from where? / out of)`. Direct verb-form prompts explicitly identify present tense (`preesens`), past tense (`imperfekti`), or conditional (`konditionaali`). Score-3 cards use a matching sentence with the target form blanked and display its English translations when coverage exists; otherwise they use the grammar prompt.
- Answers: correct form plus up to three distinct forms from the same nominal or verb profile, shuffled. A question requires at least two distinct options.
- Sentences are not required for form practice: missing coverage falls back to the grammar prompt.
- Grammar guides currently cover Genetiivi, Partitiivi, Inessiivi, Elatiivi,
  Illatiivi, Allatiivi, Essiivi, Translatiivi, plural local-case form cards,
  present passive verb cards, Comparative/Superlative adjective cards, and an
  awareness-only introduction to Finnish partitive versus total objects.
- A guided card uses one `?` control; when several guides apply, it opens a
  chooser instead of showing multiple help controls.
- Awareness guides teach useful deducible patterns without creating cards or
  scores. The `-ko/-kö` question-particle guide first appears with an active
  present singular verb prompt and remains available through contextual help.
- Verb-form prompts visually emphasize the base verb; the person-and-blank cue
  and tense label provide secondary context.

### Learning sets

- Learner-authored Markdown files under `learning-sets/` define named sets of
  at least ten existing dictionary headwords. Each declares an immutable
  lower-case kebab-case ID before its title; one set may be active at a time.
- The active set prefers its eligible score-0 vocabulary and generated form
  cards after explicit focus-word requests. Once 70% of its meaning-quizzable
  base cards reach score 2, its members may use compatible core grammar-family
  cards; deeper form families require an active learning path. Vocabulary outside
  the active set continues to use the global free-practice frontier.
- Active-set word/form surfaces join the contextual reading-break pool and
  receive a modest ranking preference. The learning-set page reports mastered
  words and eligible-form progress; each set detail lists its words,
  translations, base-card mastery state, and only form cards that its own
  curriculum has made eligible.

### Learning paths

- Learner-authored Markdown files under `learning-paths/` define ordered paths
  of one or more stable learning-set IDs. A set may appear in more than one
  path; duplicate references within one path and missing referenced set IDs are
  fatal pipeline errors.
- A step completes and releases the next set when at least 70% of its
  meaning-quizzable cards have score 2 or higher. Forms-only entries are
  excluded from that denominator.
- An active path limits batches to its current set and already completed sets.
  Its grammar frontier opens shared form families after its configured
  vocabulary-breadth thresholds are reached; a family also needs at least five
  compatible released words. A base word must still reach score 3 before its
  eligible forms appear.
- A path is complete only after every set is released and 40% of its eligible
  form cards have score 2 or higher. Forms outside reached families
  are not part of that requirement.
- The first incomplete step whose predecessors are complete is available; later
  incomplete steps are locked. Paths are optional: starting one activates its
  current available set, and completing that step offers an explicit continue
  action. Leaving the path restores ordinary free practice; selecting an
  unrelated set also leaves path mode.
- Home shows each imported path's next available set, linking to the set detail
  page. Completed paths link to their path detail instead.

### Free practice

- Without an active path, free practice uses the global vocabulary frontier.
  Its grammar waves open after 20, 50, 100, 180, and 300 base words reach score
  2, subject to the five-compatible-word guard for each family. Global mastery
  and the existing new-card ranking continue to determine which words arrive in
  practice.

## 4. Mastery rules

Every vocabulary and word-form card starts at score 0 and has a score from 0 through 3.

| Current score | Correct | Incorrect |
|---|---:|---:|
| 0 | 1 | 0 |
| 1 | 2 | 1 |
| 2 | 3 | 1 |
| 3 | 3 | 3 |

- At score 3, mastery is permanent until manually reset.
- Reset mastery asks for browser confirmation, then sets the individual card's
  score to 0; other cards are unchanged.
- After a score increase, the card's score cannot change through answers until
  the configurable score cooldown has elapsed (default: 15 minutes). Attempts
  during the cooldown are still recorded; manual reset remains immediate.
- Save scores and practice history immediately on answer submission, independently of the frontend queue.
- Track cards by exact spelling (with card type and parent base word where needed); ambiguous spellings are accepted as a v1 limitation.

## 5. Backend batch generation

Batch size is configured by `QUIZ_BATCH_SIZE` in `.env`, default `20`. For a batch of size N:

1. Select up to 70% of N from eligible score-1/2 cards.
2. In an active learning path below the 60% current-set base-card milestone, reserve one form slot and alternate it between a current-set form and an overdue form from the least-admitted earlier released set; choose that set's oldest overdue form. Fall back to the other group when the preferred group is empty. At the milestone, reserve two form slots: one current-set form and one overdue earlier-set form, with the same fallback. Each slot reduces the score-3 quota by one. Outside an active path, reserve one slot for an eligible never-practised score-0 form.
3. In an active learning path, reserve one score-0 base-word slot for the current set when it has one. Every third successfully issued batch for that path step reserves one additional base-word slot from an earlier released set, favoring the set with the lowest share of base cards at score 1 or higher. If the current set has no new base word, its ordinary slot uses an earlier released set instead.
4. Select the remaining score-3 quota from eligible score-3 cards.
5. If slots remain, select score-0 cards up to a total of five (including reserved cards).

For the default N=20, a normal active-path batch with one new form and a current-set base word has quotas of 14 score-1/2, 4 score-3, 1 reserved new form, and 1 current-set base word. Once the current set reaches 60% base-card score-2 progress, a second available new form changes that to 14 score-1/2, 3 score-3, 2 reserved new forms, and 1 current-set base word. Every-third batches use one further earlier-set base slot, reducing score-3 by one. Without a reservation, its slot returns to score-3 reinforcement. Do not redistribute unused review quota between the score groups or perform further backfilling. Return an undersized batch if necessary.

Within each score group, select the **least recently practiced** cards first, prioritizing never-practiced cards. A form that stays eligible and unintroduced through three successfully issued batches is overdue. For active paths, the earlier-set fairness slot first selects the released earlier set with the lowest admitted-form share, then its oldest overdue form; current-set and fallback choices use exact single-word form frequency rank, with unranked and equal-ranked forms randomized. Preserve the initially selected vocabulary/form mix for any remaining score-0 fallback slots, then rank vocabulary by focus request, active learning-set membership, frequency, and contextual usefulness. A score-0 card is available to this step only when its current learning journey makes it eligible. Never duplicate a card within a batch. Mix vocabulary and word-form questions and shuffle their presentation order.

Examples when score-0 availability includes an eligible never-practised form
(available score 1/2, score 3, score 0 → selected):

- 20, 20, 20 → 14 + 5 + 1 = 20
- 8, 20, 20 → 8 + 5 + 1 + 4 = 18
- 20, 2, 20 → 14 + 2 + 1 + 3 = 20
- 5, 3, 2 → 5 + 3 + 1 + 1 = 10
- 0, 0, 20 → 1 + 4 = 5

Without an eligible never-practised form, the former 14/6 review allocation
applies before the ordinary score-0 fallback.

## 6. Continuous frontend quiz queue

- The **frontend alone** owns, stores, and restores the active queue; the backend never persists or tracks it.
- Request an initial backend batch if no valid saved queue exists.
- After each **Next**, remove the answered question.
- When **three or fewer unanswered questions remain**, request a new batch and append it. The progress bar decreases as questions are removed and fills again when a batch is appended.
- Save unanswered questions locally so the learner can resume the exact queue after navigation, refresh, or restart.
- If local queue data is missing, corrupt, or incompatible, discard it and fetch a fresh batch.
- The user may practice continuously without artificial session boundaries.

## 7. Import pipeline

The terminal-only pipeline reads:

- `dictionary.txt`: `talo - house / home`
- `lexicon/kaikki.org-dictionary-Finnish-words.jsonl`: local Kaikki morphology source, indexed locally by the pipeline
- `frequency/fi_50k.txt`: `on 4061285`
- `sentences/*.txt`: `Minä olen Liisa. - My name is Liisa. / I am Liisa.`
- `reading-texts/*.md`: Finnish-only source texts for the Reading library. The
  generator creates a path, learning sets, and the linked unlockable text.

Input rules:

- Only exact ` - ` and ` / ` separators are accepted.
- Ignore blank lines and lines beginning with `#`.
- Skip malformed lines and report them.
- Import every `.txt` file in `sentences/`.
- Ignore the retained legacy `passages/` folder; it is no longer imported.
- Require exactly one word and a positive frequency count per frequency-list
  line; reject missing, malformed, or duplicate frequency entries fatally.
- Merge duplicate Finnish sentences by **exact Finnish text**, combining distinct English translations.
- Store sentences independently from words/forms and index them for recommendations and score-3 contextual reinforcement.
- Build a content-only case-folded sentence-token index for scalable lookup and
  contextual sentence weighting.
- Do not use AI to generate or validate content in v1. Sentences can be added manually or imported from Tatoeba after formatting.

A normal run **replaces exactly two artifacts**: the content SQLite database and a human-readable import report. A `--dry-run` generates only the report and leaves the existing content database untouched. The pipeline **never touches** the separate progress SQLite database. After regeneration, restarting the app is acceptable; no live reload is required.

## 8. Data ownership and persistence

| Data | Storage | Owner |
|---|---|---|
| Vocabulary, meanings, forms, sentences, translations, frequency ranks | Content SQLite | Import pipeline |
| Mastery scores, last-practiced timestamps/history | Separate progress SQLite | Backend |
| Active unanswered quiz queue | Browser-local persistence | Frontend |

Content database IDs are not stable progress identifiers. Regenerating content must preserve progress for cards with matching exact spellings.

## 9. Technical and delivery constraints

- **Frontend:** React + Vite + React Router.
- **Backend:** Python + FastAPI.
- **Databases:** Two separate SQLite files (content and progress).
- **Configuration:** `.env`, including `QUIZ_BATCH_SIZE=20`.
- **Local development:** One command, `npm run dev`, launches frontend and backend together.
- No authentication, cloud hosting, Docker requirement, settings page, in-app pipeline controls, or keyboard shortcuts in v1.
- Prefer minimal dependencies and the fastest path to a functioning local MVP.

## 10. Acceptance criteria

- [ ] All three input sources import with exact delimiter and malformed-line rules.
- [ ] Normal and dry-run pipeline outputs follow the two-artifact/one-report contract.
- [ ] Regenerating content does not modify progress data.
- [ ] Home shows accurate daily practice activity and streak information.
- [ ] Recommendations show contextual, frequency-first unknown words with examples.
- [ ] Vocabulary questions show all meanings and randomized distractors.
- [ ] Mastered vocabulary unlocks separate word-form cards, excluding the redundant singular base form.
- [ ] Word-form questions use Kaikki-derived grammar prompts and same-profile distractors.
- [ ] Words without applicable Kaikki profiles remain available as vocabulary cards.
- [ ] Every answer immediately updates grading, mastery score, and persistence.
- [ ] Score transitions, permanent mastery, and manual resets behave exactly as specified.
- [ ] Batch selection obeys the strict 70% / 30% / up-to-5 algorithm and least-recently-practiced priority.
- [ ] The frontend queue automatically appends new batches at three or fewer remaining questions.
- [ ] The queue survives page navigation and app restart; lost local queue data triggers a fresh batch.
- [ ] The app runs locally with `npm run dev`.

## 11. Deferred

AI-generated sentences, grammatical explanations, morphological matching, advanced ambiguity handling, cloud deployment, accounts, synchronization, settings UI, and additional management screens.

---

**Status:** PRD draft for review. Detailed database schemas, API contracts, and implementation tasks belong in the subsequent technical specification and implementation plan.
