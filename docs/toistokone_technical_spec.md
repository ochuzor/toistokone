# Technical Specification — ToistoKone

**Status:** Draft 1.0  
**Companion:** `toistokone_prd.md`
**App name:** ToistoKone (repository: `toistokone`; Python package: `toistokone`; UI title: ToistoKone)  
**Target:** Small hosted classroom deployment with shared course content, invite-only learner accounts, Caddy-managed HTTPS, and no AI generation.

**Deployment:** In production, Caddy serves the built React application and proxies `/api/*` to a single localhost-only Uvicorn process. `APP_ENV=production` enables Secure, HTTP-only, SameSite=Lax session cookies; `ALLOWED_HOSTS` configures FastAPI host-header validation. The service runs as a non-root `toistokone` user, with all mutable SQLite data below its writable `data/` directory.

## 1. Architecture

- **Frontend:** React + TypeScript + Vite + React Router. Routes `/` (home) and `/practice` (continuous quiz).
- **Backend:** Python 3.11+ with FastAPI, Pydantic, standard-library `sqlite3` (no ORM required for v1).
- **Databases:** `data/content.sqlite` (replaced by pipeline) and `data/users.sqlite` (accounts, sessions, and user-scoped progress; owned by the running backend and never touched by pipeline).
- **Pipeline:** Python CLI reading plain-text inputs and producing `data/content.sqlite` and `reports/import-report.md`; dry-run produces only the report.
- **Development:** root `npm run dev` starts backend and frontend together; Vite proxies `/api` to FastAPI. Bind to localhost only.
- **Configuration:** root `.env`, with `QUIZ_BATCH_SIZE=20`. Backend reads it on startup; no settings UI.

**Suggested repository layout** (paths are proposed conventions, not product requirements):

```text
toistokone/
  .env.example
  package.json                  # root dev script, using concurrently
  dictionary.txt
  lexicon/
    kaikki.org-dictionary-Finnish-words.jsonl  # local, ignored source
  frequency/
    fi_50k.txt
  sentences/                   # any number of *.txt files
  reading-texts/               # authored Finnish Markdown sources for generated reading paths
  generated-reading-content/   # generated paths, sets, and unlockable reading texts
  data/
    content.sqlite             # generated, disposable
    users.sqlite               # accounts, sessions, and user progress; never pipeline-owned
    kaikki-forms.sqlite        # generated local morphology index
    kaikki-locations.sqlite    # generated Kaikki JSONL entry locator
  reports/                     # generated, ignored review reports
    import-report.md
  backend/
    requirements.txt
    app/
      main.py
      config.py
      db.py
      models.py
      quiz.py
      sentences.py
    pipeline.py
    tests/
  frontend/
    package.json
    src/
      App.tsx
      pages/Home.tsx
      pages/Practice.tsx
      lib/api.ts
      lib/queue.ts
      components/
```

## 2. Content database (`content.sqlite`)

All imported content is regenerated from source files. Use foreign keys, unique constraints and indexes. Keep a single Finnish sentence with many English translations.

```sql
PRAGMA foreign_keys = ON;

CREATE TABLE vocabulary (
  id INTEGER PRIMARY KEY,
  finnish TEXT NOT NULL UNIQUE,
  meaning_quizzable INTEGER NOT NULL CHECK (meaning_quizzable IN (0, 1))
);
CREATE TABLE vocabulary_meanings (
  vocabulary_id INTEGER NOT NULL REFERENCES vocabulary(id) ON DELETE CASCADE,
  meaning TEXT NOT NULL,
  ordinal INTEGER NOT NULL,
  PRIMARY KEY (vocabulary_id, meaning)
);
CREATE INDEX idx_vocabulary_meanings_vocab ON vocabulary_meanings(vocabulary_id);

CREATE TABLE word_forms (
  id INTEGER PRIMARY KEY,
  vocabulary_id INTEGER NOT NULL REFERENCES vocabulary(id) ON DELETE CASCADE,
  card_key TEXT NOT NULL,
  form TEXT NOT NULL,
  profile TEXT NOT NULL,
  prompt_label TEXT NOT NULL,
  UNIQUE (vocabulary_id, card_key)
);
CREATE INDEX idx_word_forms_vocab ON word_forms(vocabulary_id);

CREATE TABLE word_connection_groups (
  key TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  kind TEXT NOT NULL CHECK (kind IN ('network', 'pattern'))
);
CREATE TABLE word_connection_edges (
  group_key TEXT NOT NULL REFERENCES word_connection_groups(key) ON DELETE CASCADE,
  source_vocabulary_id INTEGER NOT NULL REFERENCES vocabulary(id) ON DELETE CASCADE,
  target_vocabulary_id INTEGER NOT NULL REFERENCES vocabulary(id) ON DELETE CASCADE,
  ordinal INTEGER NOT NULL,
  PRIMARY KEY (group_key, ordinal)
);

CREATE TABLE learning_sets (
  key TEXT PRIMARY KEY,
  title TEXT NOT NULL
);
CREATE TABLE learning_set_words (
  set_key TEXT NOT NULL REFERENCES learning_sets(key) ON DELETE CASCADE,
  vocabulary_id INTEGER NOT NULL REFERENCES vocabulary(id) ON DELETE CASCADE,
  PRIMARY KEY (set_key, vocabulary_id)
);

CREATE TABLE sentences (
  id INTEGER PRIMARY KEY,
  finnish TEXT NOT NULL UNIQUE
);
CREATE TABLE sentence_translations (
  sentence_id INTEGER NOT NULL REFERENCES sentences(id) ON DELETE CASCADE,
  english TEXT NOT NULL,
  ordinal INTEGER NOT NULL,
  PRIMARY KEY (sentence_id, english)
);
CREATE INDEX idx_sentence_translations_sentence ON sentence_translations(sentence_id);
CREATE TABLE sentence_tokens (
  token_casefold TEXT NOT NULL,
  sentence_id INTEGER NOT NULL REFERENCES sentences(id) ON DELETE CASCADE,
  PRIMARY KEY (token_casefold, sentence_id)
);
CREATE INDEX idx_sentence_tokens_sentence ON sentence_tokens(sentence_id);
CREATE TABLE reading_texts (
  key TEXT PRIMARY KEY,
  title TEXT NOT NULL,
  learning_path_key TEXT NOT NULL REFERENCES learning_paths(key) ON DELETE CASCADE,
  difficulty INTEGER NOT NULL CHECK (difficulty BETWEEN 1 AND 3),
  source TEXT
);
CREATE TABLE reading_text_paragraphs (
  reading_text_key TEXT NOT NULL REFERENCES reading_texts(key) ON DELETE CASCADE,
  ordinal INTEGER NOT NULL,
  heading TEXT,
  finnish TEXT NOT NULL,
  PRIMARY KEY (reading_text_key, ordinal)
);
CREATE TABLE reading_text_tokens (
  reading_text_key TEXT NOT NULL REFERENCES reading_texts(key) ON DELETE CASCADE,
  token_casefold TEXT NOT NULL,
  PRIMARY KEY (reading_text_key, token_casefold)
);
CREATE INDEX idx_reading_text_tokens_token ON reading_text_tokens(token_casefold, reading_text_key);
CREATE TABLE frequency_words (
  token_casefold TEXT PRIMARY KEY,
  frequency_rank INTEGER NOT NULL UNIQUE,
  frequency_count INTEGER NOT NULL CHECK (frequency_count > 0)
);
CREATE TABLE content_metadata (
  key TEXT PRIMARY KEY,
  value TEXT NOT NULL
);
```

**Grammar-card generation:** The pipeline indexes the local Kaikki JSONL source and generates nominal, verb, and adjective-comparison cards for matching dictionary headwords. Adjective entries can generate direct `adjective:comparative` and `adjective:superlative` cards from Kaikki comparison tags, including irregular forms. Comparative unlocks after base-vocabulary mastery and Superlative after Comparative mastery; base adjective text is a valid answer option for the comparison profile. Existing nominal and verb profiles retain their documented POS gates and progression.

**Verb-form presentation:** The practice screen presents a verb card's base form
as the visual anchor. Its person-and-blank cue is smaller supporting context,
followed by the present, past, or conditional tense label.

**Forms-only entries:** A dictionary word with an uppercase initial and English
meanings all exactly matching its Finnish spelling is imported with
`meaning_quizzable = 0`. It remains available for Kaikki form generation and
known-word filtering, but has no vocabulary card, vocabulary score, focus-word
request, or mastery-statistics entry. Its form cards bypass the usual base-card
mastery gate. This virtual mastery is limited to form eligibility.

**Learning sets:** Direct-child `learning-sets/*.md` files begin with a `---`,
`id: lower-case-kebab-id`, `---` block, then contain a single H1 title and a
bullet list of at least ten exact dictionary headwords. The pipeline rejects
missing, malformed, or duplicate IDs; missing titles; undersized sets;
malformed entries; duplicates within a set; and words absent from
`dictionary.txt`. It stores the declared ID as the stable set key in the
content database with vocabulary membership; generated forms inherit their base
word's membership. The import report warns about set-specific sentence coverage.
Each user's rows in `users.sqlite` store at most one selected set key. They may also store one
optional active path and that path's current set. Score-0 candidate ranking
prefers active-set vocabulary after focus requests and active-set forms before
other forms; review quotas are unchanged. Reading breaks add active-set surfaces
to their candidates and apply a small matching-sentence bonus.
The API lists set summaries at `GET /api/learning-sets` and exposes a selected
set's member words, meanings, base-card scores, and introduced-form mastery
counts at `GET /api/learning-sets/{set_key}`. A standalone set introduces forms
only after 70% of its meaning-quizzable base cards reach score 2 and the core
family has five compatible words; each individual form still requires a
score-3 base card. The frontend presents that detail at
`/learning-sets/:setKey`.

**Learning paths:** Direct-child `learning-paths/*.md` files use the same
stable-ID header and H1 title format as learning sets, followed by ordered
learning-set IDs. Optional `next-path` metadata names a successor path. The
pipeline rejects malformed, missing, or duplicate path IDs; unknown referenced
set or successor IDs; successor cycles; and duplicates within a path. It stores
paths, optional successors, and ordered memberships in the content database; a
set may be reused in different paths. `GET /api/learning-paths` lists live summaries and
`GET /api/learning-paths/{path_key}` returns ordered steps. A step completes
when at least 70% of meaning-quizzable vocabulary cards have score at least 2;
the first incomplete step after a fully completed prefix is available and later
steps are locked. A learner may optionally activate a path: batches then use
only the current set and earlier completed sets. The journey policy reads the
path's imported grammar thresholds, opens compatible shared form families when
their breadth threshold is reached, and still requires a score-3 base card for
each form. The path completes once all steps are released and 40% of the form
cards actually introduced by its reached frontier have score at least 2.
Leaving the path clears its selected set. Selecting an unrelated set also leaves
path mode. Missing paths after an import are ignored as inactive.
Each path summary includes its first available step, if any, so Home can show
the recommended next set without fetching every path detail. A completed path
also includes a live completion recap: base and introduced-form score-2 progress,
opened grammar families, and its optional successor. Home and the path detail
page present this recap persistently. Choosing an incomplete successor uses the
normal path activation action; completion does not automatically leave or switch
the active path.

When an active path's current set first reaches its 70% base-card threshold,
Practice offers one persisted milestone before optional word-connection or
reading interludes. `users.sqlite` records acknowledgement by path and set.
The learner may explicitly activate the newly available next set from the
notice; dismissal leaves the queue and active set unchanged. Final-set notices
have no advance action, because path-level form completion remains separate.

**Journey modes:** `journey.py` owns the shared grammar-family wave policy.
Active paths use their configured thresholds over released path vocabulary.
Without a path, free practice uses the default `20, 50, 100, 180, 300`
thresholds over all vocabulary. A standalone active set retains global candidate
selection but overrides its own member forms with the core wave after 70% of its
meaning-quizzable base cards reach score 2. Every mode requires five compatible
qualified words before opening a family and a score-3 base card before a word's
forms become eligible. The practice-context revision includes the active mode's
frontier so stale browser queues are replaced after eligibility changes.
`GET /api/learning-journey` exposes the authenticated learner's current mode,
base-card progress, open families, next threshold, and families waiting for
compatible words. Active learning-path and standalone-set detail pages show it
as an expandable explanation; Home does the same during free practice. Each
queued quiz card also includes read-only journey-explanation metadata, which
Practice presents on demand. These explanations describe eligibility and the
card's review role; they do not affect selection or progression.

**Grammar guides:** Direct-child `grammar-guides/*.md` files use metadata for a
stable guide ID, a concise summary, and at least two
Finnish-English examples, followed by an H1 title and Markdown detail text. The
default form-guide metadata uses one supported `form`; an awareness guide uses
`kind: awareness` plus one or more supported comma-separated `triggers`.
An awareness guide can add comma-separated `words` to restrict those form
triggers to exact dictionary base words. The pipeline validates every target
word and stores the associations with the guide.
Sentence-specific awareness guides instead use a supported `sentence` trigger;
their Kaikki-verified surfaces are compared only with a selected score-3
sentence-cloze prompt. Imperative guidance recognises affirmative second-person
singular and plural command forms for every dictionary verb, and treats those
surfaces as tracked by content health without creating cards. Possessive
guidance recognises single-word possessive nominal surfaces for dictionary
entries and also treats them as tracked by content health, without creating
cards. When the `question-particle` awareness guide is present, Content Health
also recognises a single terminal `-ko/-kö` on an otherwise tracked surface.
The `puhekieli/mappings.md` table maps standard Finnish single-token surfaces
to manually curated spoken equivalents. A `sentence: spoken` awareness guide
uses these mappings only for selected reading-break sentences when the mapped
standard surface is mastered. It neither creates cards nor changes quiz answer
forms, while treating mapped spoken surfaces as tracked by Content Health.
Context-dependent pairs that are also valid standard Finnish forms belong in
learning-set or learning-path landmarks instead of this automatic mapping
table.
Guides may declare comma-separated `requires` guide IDs; the pipeline validates
them and practice exposes the guide only after each prerequisite has been
acknowledged. Negative conditional, present passive, and imperative patterns
use this mechanism and their verified
multi-word surfaces are also treated as tracked by Content Health.
The content database stores guide text and its form associations. The pipeline
rejects malformed metadata, duplicate IDs, missing examples, and
unsupported form keys during preflight. `users.sqlite` stores a user-scoped guide key and
acknowledgement timestamp in `grammar_guide_progress`; it is independent of
card progress. A batch includes optional guide summary metadata for matching
form cards. More than one guide may target the same form; quiz responses return
an ordered list and the practice UI exposes them through one help control.
Only one unseen guide is introduced ahead of a given queued question. Awareness
guides introduce only on score-0–2 grammar prompts, but remain available through
help for score-3 sentence-cloze cards.

**Guidance engine:** `backend.app.guidance` owns delivery policy for imported
grammar guides, sentence notes, and learning landmarks. Quiz and reading-break
payloads retain their source content and include an ordered `guidance` bundle
of automatic candidates, on-demand help, and landmark reminders. On an
ordinary card, an unseen active landmark takes precedence over an unseen form
guide, which takes precedence over an eligible awareness guide. Sentence notes
never introduce themselves. On reading breaks, the first unseen applicable
guide may introduce itself; notes remain behind each sentence's `?` control.
The frontend acknowledges an item using the existing progress endpoints and
suppresses it in the loaded queue, so at most one automatic introduction
interrupts a card. This policy preserves the existing source-specific gates.
`GET /api/grammar-guides/{guide_key}` returns the full guide and
`POST /api/grammar-guides/{guide_key}/seen` idempotently records acknowledgement.
The frontend interstitial leaves the queued card in place; later help uses the
same summary. The Finnish-object awareness guide uses existing Genetiivi,
Partitiivi, nominative-plural, plural-Partitiivi, and personal-pronoun
accusative form cards; it introduces no new card, parser, or scoring rule.

**Sentence grammar notes:** Direct-child `sentence-notes/*.md` files define a
stable note ID, exact imported Finnish `sentence`, parent `guide`, summary, H1
title, and Markdown explanation. The pipeline validates note IDs, parent guide
IDs, and source sentences before replacing the content database. A note is
returned only for the current user after its parent guide has been acknowledged;
it may appear with other contextual help in sentence reading breaks and score-3
sentence-cloze cards. Notes never trigger an introduction, update progress, or
change selection and scoring.

**Word connections:** Direct-child `word-connections/*.md` files define a
stable lower-case kebab-case ID, a `network` or `pattern` type, an H1 title,
and one or more `- source -> related word` relationships. Both words must be
exact dictionary headwords. The content database stores groups, ordered edges,
and dictionary meanings for the related word. After 20 ordinary answered
cards, the guidance policy selects the least-recently prompted group with at
least one source whose vocabulary card has score 3; it returns only that
mastered source's relationships. Learner-specific prompt history lives in
`word_connection_progress`. Choosing either the invitation's show or decline
action records the opportunity and requires another 20 ordinary answers before
that group is due again. The interlude is optional exposure only: it never
creates quiz cards, records an answer, changes mastery, or alters journey
progress.
Supported targets are `nominal:genitive`, `nominal:partitive`,
`nominal:nominative-plural`, `nominal:accusative`,
`nominal:partitive-plural`, `nominal-plural:accusative`,
`nominal-plural:partitive`, `nominal:inessive`, `nominal:elative`,
`nominal:illative`, `nominal:allative`, `nominal:essive`,
`nominal:translative`, and the six ordinary plural local case targets, plus
`verb:present-passive`, the three active present singular verb forms (for
awareness-guide triggers), `adjective:comparative`, and
`adjective:superlative`.

**Import preflight:** Dictionary entries, learning-set membership, Kaikki
source/index availability, and the required frequency list are validated before
the pipeline rebuilds any morphology or recommendation index. Fatal preflight
errors write the import report and leave the existing content and progress
databases unchanged. Malformed dictionary or sentence lines remain non-fatal
diagnostics and are skipped as before.

**Sentence and reading-text storage:** The pipeline builds one reusable in-memory sentence-support index during an import, then uses it for content health, path readiness, coverage, recommendations, and `sentence_tokens` output. The database table contains distinct case-folded Unicode tokens for contextual recommendations and score-3 form reinforcement. No sentence-to-form association table is persisted. Generated Reading-library texts are stored with ordered paragraphs and distinct `reading_text_tokens`. `frequency_words` stores the required frequency source for contextual word recommendations; it is content-only and has no progress state. Legacy `passages/` files are intentionally ignored.

**Generated reading paths:** `reading-texts/` holds authored Finnish Markdown source texts. `backend.reading_path_generator` resolves their words through Kaikki, writes a review report, and only after all base words are already in the dictionary replaces that source's `generated-reading-content/<id>/` path, set, and linked reading-text artifacts. Sources support optional `source:` provenance and repeatable `resolve: surface -> dictionary entry` overrides. The generator ignores numeric dates, web addresses, and capitalized hyphenated proper-name compounds; it greedily matches known multiword dictionary entries before sending remaining tokens to Kaikki. The pipeline imports generated artifacts alongside authored paths and stores optional source provenance without exposing it in the API or UI. A reading text records its generated path and a 1–3 frequency/length-based difficulty level. A learner permanently unlocks it when 70% of its unique meaning-quizzable path vocabulary reaches score 2; forms-only entries do not count toward the gate.

## 3. User database (`users.sqlite`)

The backend creates this database on first launch and retains it across all content imports. It contains accounts, sessions, and user-scoped progress. Progress keys are based on spelling, not IDs from the regenerated content database; each progress table has a `user_id` scope. SQLite uses WAL mode and a five-second busy timeout for the small classroom workload.

```sql
CREATE TABLE card_progress (
  user_id INTEGER NOT NULL,
  card_type TEXT NOT NULL CHECK (card_type IN ('vocabulary', 'word_form')),
  base_word TEXT NOT NULL,
  target_form TEXT NOT NULL DEFAULT '',
  score INTEGER NOT NULL DEFAULT 0 CHECK (score BETWEEN 0 AND 3),
  last_practiced_at TEXT,           -- UTC ISO-8601
  last_score_increased_at TEXT,     -- UTC ISO-8601; nullable until first increase
  attempt_count INTEGER NOT NULL DEFAULT 0,
  correct_count INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (user_id, card_type, base_word, target_form)
);
CREATE INDEX idx_card_progress_user_score_time ON card_progress(user_id, score, last_practiced_at);

CREATE TABLE practice_attempts (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL,
  attempt_id TEXT NOT NULL UNIQUE, -- client-generated UUID for retry safety
  card_type TEXT NOT NULL,
  base_word TEXT NOT NULL,
  target_form TEXT NOT NULL DEFAULT '',
  correct INTEGER NOT NULL CHECK (correct IN (0, 1)),
  score_before INTEGER NOT NULL,
  score_after INTEGER NOT NULL,
  answered_at TEXT NOT NULL
);
CREATE INDEX idx_attempts_user_card ON practice_attempts(user_id, card_type, base_word, target_form, answered_at);

CREATE TABLE issued_questions (
  question_id TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  card_json TEXT NOT NULL,
  options_json TEXT NOT NULL,
  correct_option_id TEXT NOT NULL,
  issued_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  answered_at TEXT,
  answered_attempt_id TEXT,
  answered_selected_option_id TEXT
);
CREATE INDEX idx_issued_questions_expiry ON issued_questions(expires_at);

CREATE TABLE active_learning_set (
  singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
  set_key TEXT NOT NULL
);
```

Key conventions:
- Vocabulary: `('vocabulary', exact_base_spelling, '')`.
- Word form: `('word_form', root_dictionary_spelling, exact_form_spelling)`.
- Preserve exact input spelling for keys; matching in sentences alone is case-insensitive. Ambiguity/homographs are explicitly not resolved in v1.
- Missing progress rows mean score 0, no attempts, never practiced. Do not eagerly create rows for all imported content.
- When content disappears, retain orphaned progress rows; they simply do not appear in current quiz eligibility or home statistics.
- If a vocabulary card is manually reset below 3, its existing word-form progress is **retained** but those forms become ineligible until the parent reaches 3 again.

### Atomic answer submission

Within a transaction: check whether `attempt_id` already exists; if yes return the stored result without changing score again. Otherwise read score and `last_score_increased_at`. If the configured `CARD_SCORE_COOLDOWN_MINUTES` has not elapsed since that timestamp, retain the score; otherwise apply the transition. Insert/update progress, insert the attempt, commit, and return the score. An incorrect answer at score 0 stays 0; at score 1 stays 1; at score 2 becomes 1; at score 3 stays 3. A correct answer increments up to 3. Record `last_score_increased_at` only when score rises. Every answer updates last-practiced time and history, including cooldown-blocked and score-3 attempts. Existing progress databases are migrated in place to add the timestamp column.

Manual reset changes only the selected card's `score` to 0; it does not delete its attempt history. It is a separate action from answering.

### Classroom administration and recovery

`ADMIN_USERNAME` is the sole source of administrator authority. When configured, startup requires that active existing username and makes it the sole administrator. When blank or omitted, startup clears administrator roles and all in-app administration is unavailable. Administrators create active learner accounts with server-generated temporary passwords; learners must replace those passwords before accessing practice APIs. Administrators can reset a learner to a fresh temporary password or deactivate an account, which revokes its sessions while preserving progress. Content health and vocabulary recommendations are administrator-only diagnostics, hidden from learners and protected at the API boundary. Daily systemd backups retain 14 local snapshots using SQLite backup copies for account, content, and progress databases plus an archive of course input files. Local snapshots do not protect against complete VPS loss.

## 4. Import pipeline

### Inputs and exact syntax

```text
# dictionary.txt
# Finnish base word - English meaning / additional meaning
talo - house / home

# lexicon/kaikki.org-dictionary-Finnish-words.jsonl
# local Kaikki source; located through data/kaikki-locations.sqlite and parsed into data/kaikki-forms.sqlite

# frequency/fi_50k.txt
on 4061285

# sentences/lesson-01.txt
Minä olen Liisa. - My name is Liisa. / I am Liisa.
```

Rules:
- Parse only `.txt` files directly under `sentences/`, in deterministic sorted filename order.
- Ignore empty/whitespace-only lines and lines whose **first character** is `#` (do not treat leading-space `#` as a comment unless later agreed).
- Require exactly one ` - ` separator between left and right, with nonempty trimmed sides.
- Split right-hand values only on exact ` / `, require each to be nonempty after trimming; do not accept alternative separators.
- Keep Finnish dictionary headwords unique; the one-time deduplication command merges distinct meanings into the first occurrence when imported content creates duplicates.
- Preserve Finnish spelling and case, sentence punctuation, and translation text, except trimming outer whitespace.
- Malformed lines are skipped and reported with filename, line number and reason; continue importing other lines.
- Deduplicate identical Finnish sentences across files using exact text, merge unique English translations preserving first-seen order; report duplicate sentence and translation counts.
- Generate Kaikki cards only for the configured nominal and verb profiles. Include six two-word present-indicative negative verb constructions, but skip other negative, multi-word, rare, possessive, and passive forms other than the affirmative present-indicative passive; report words without a usable profile and alternate candidates.
- Require `frequency/fi_50k.txt`. Each line has one word and a positive integer count. Store case-folded tokens in source order as frequency ranks; a missing, malformed, non-positive, or duplicate entry is fatal.

### Output and safety

Normal run:
1. Parse/validate all sources and build an in-memory normalized representation.
2. Create a **temporary** content SQLite file and load it transactionally.
3. Build indexes, run `PRAGMA foreign_key_check` and `PRAGMA integrity_check`.
4. Atomically replace `data/content.sqlite` only after successful build.
5. Replace `reports/import-report.md` with a human-readable Markdown report.

Dry run (`python -m backend.pipeline --dry-run`): parse/validate and replace `reports/import-report.md`; do not create, open for writing, or replace `data/content.sqlite`. It may build or refresh the ignored reusable Kaikki index. Neither mode ever writes to `users.sqlite`.

Suggested CLI: `python -m backend.pipeline [--dry-run]`. Running the pipeline while the backend is active is unsupported for v1; restart the app after rebuilding.

Report should include imported vocabulary/forms/sentences/translations/frequency entries, Kaikki index rebuild status, words without usable profiles, alternate form candidates, duplicates, diagnostics, and fatal validation errors. Exactly two content artifacts on a successful normal run, one on dry-run; the local reusable Kaikki index is built or refreshed separately from content replacement. A fatal source or frequency error writes only the report and leaves the prior content database intact.

## 5. Quiz selection algorithm

Let `N = QUIZ_BATCH_SIZE` (positive integer). For v1 use `quota_12 = floor(0.7 * N)` and `quota_3 = N - quota_12`. **Rounding for sizes other than 20 is a proposed convention requiring confirmation.**

1. Build eligible cards from the learner's current journey scope: free practice uses all content; a standalone set retains that global candidate scope while prioritizing its members and opening their core form frontier after its own gate; an active path restricts cards to its released sets through its current set. Generated grammar cards also require base-vocabulary score 3 (or a forms-only entry), an open grammar family, and at least two distinct options in their nominal or verb profile. Eligibility means that a score-0 card may enter a future batch; it does not reserve a place in one.
2. From score 1–2 cards, select up to `quota_12`.
3. If at least one eligible never-practised score-0 word-form card exists, reserve one introduction slot for it and reduce `quota_3` by one; otherwise preserve the full `quota_3` score-3 allocation.
4. In an active learning path, reserve one base-foundation slot for a score-0 meaning card from the current set and reduce `quota_3` by one more. If that set has no new base card, use an earlier released set instead. Every third successfully issued batch for the same user, path, and current set reserves one additional base-foundation slot from an earlier released set. Choose earlier sets by their proportion of base cards at score 1 or higher, lowest first, then path order. If no appropriate base card exists, do not reserve the slot.
5. From score-3 cards, select up to the resulting `quota_3`.
6. Fill the form slot with the highest-priority eligible form. Fill base-foundation slots with score-0 vocabulary cards from their selected set; they may be previously attempted after never-practised candidates from that set.
7. If the result contains fewer than `N` cards, select further score-0 cards once, up to a total of five score-0 cards including the reserved cards.
8. **Do not backfill** missing score-1/2 or score-3 allocations from other review buckets.
9. Preserve the initially selected vocabulary/form mix in the remaining score-0 fallback selection. Rank its never-practised vocabulary slots as follows: oldest focus-word request, active learning-set membership, then frequency band, contextual breadth, reinforcement potential, sentence support, learning-chain diversity, and exact frequency rank. An optional same-band learning-chain companion may join the selected new vocabulary.
10. Store user-scoped form-introduction state and active-path base-introduction cadence when a batch is successfully issued. An eligible, never-practised form increments its waiting count unless it is selected; selected forms are marked introduced. If it ceases to be eligible before introduction, discard its waiting state. After three issued batches, a form is overdue and ranks ahead of all ordinary new forms globally, oldest availability first. Otherwise rank the reserved form and any never-practised fallback form slots with active learning-set forms first, then the exact single-word form's `frequency_words.frequency_rank`; unranked forms follow ranked forms and equal ranks remain randomized. Multi-word forms have no surface-frequency rank and therefore follow ranked single-word forms.
11. Never repeat a card within a batch.
12. Within each bucket, order by `last_practiced_at` ascending, with NULL first; break ties randomly.
13. For score-3 selected word-form cards, choose a mastery-weighted exact matching sentence, blank every target occurrence, and include its translations. If no match exists, generate the stored base-word and grammar-label prompt. Score-0–2 cards always use the grammar-label prompt.
14. Generate answer options and shuffle cards and options before returning.

Example results at N=20 when score-0 availability includes an eligible
never-practised form and an active-path base-foundation candidate:

| Available (score 1–2, score 3, score 0) | Result |
|---|---|
| (20, 20, 20) | 14 + 4 + 1 form + 1 current base = 20 |
| (20, 20, 20), every third batch | 14 + 3 + 1 form + 1 current base + 1 earlier base = 20 |
| (8, 20, 20) | 8 + 4 + 1 form + 1 current base + 4 fallback = 18 |
| (20, 2, 20) | 14 + 2 + 1 form + 1 base + 2 fallback = 20 |
| (5, 3, 2) | 5 + 3 + 1 form + 1 base = 10 |
| (0, 0, 20) | 1 form + 1 base + 3 fallback = 5 |

Without an eligible never-practised form or active-path base candidate, the
full 14/6 review allocation remains in place before the ordinary score-0
fallback. Each missing reservation returns one score-3 slot.

**Important:** Batch uniqueness is per request only. Because the backend never tracks the active frontend queue, a later batch can include a card still queued locally. The frontend should filter duplicates against its remaining queue and append only unique cards. Do not ask the backend to persist queue state.

## 6. Question construction

### Vocabulary

- Prompt: exact Finnish base word.
- Correct option: all English meanings for that vocabulary entry, displayed together as `meaning 1 / meaning 2`.
- Distractors: up to three **random** other vocabulary entries' complete meaning groups; ensure no duplicate option text and no identical group to the correct answer.
- Shuffle options; return a stable `option_id` and the correct `option_id` to allow immediate client-side highlighting.

### Word form

- Prompt: score-0–2 cards use the base word plus the stored grammar label, such as `talo — Inessiivi (missä?)` or `tehdä — hän ____`. Score-3 cards use a matching sentence with every target occurrence blanked when one exists.
- English translations: sentence translations for contextual score-3 cards; none for grammar-prompt cards.
- Options: target form plus up to three **distinct** options from its same-profile Kaikki forms; randomize. Exclude the card when this produces fewer than two distinct options.

Contextual prompts reuse their form card's existing mastery score; score 3 remains permanent unless manually reset.

## 7. HTTP API (`/api`)

All JSON is UTF-8. Use predictable error responses (`{ "detail": "..." }`). Use Pydantic request/response models.

### `GET /api/health`

Returns `{ "status": "ok" }`, optionally with content database availability.

### `GET /api/stats`

Returns local-time daily activity and the current practice streak. It does not
return a global vocabulary or form-mastery denominator:

```json
{
  "activity": {
    "today": { "date": "2026-12-01", "attempts": 12, "correct": 10,
      "accuracy_percent": 83.33, "unique_cards": 8, "score_increases": 4,
      "newly_mastered": 1 },
    "days": [],
    "streak_days": 3
  }
}
```

Learning-set and learning-path endpoints provide curriculum progress instead.
Their form totals include only cards whose grammar family is open and whose
base word has reached score 3; locked future path steps report no introduced
form cards.

### `POST /api/quiz/batch`

Request `{}`; batch size comes from backend `.env`, not from the frontend.

Response example (illustrative, not real content):

```json
{
  "questions": [
    {
      "question_id": "random-uuid",
      "card": { "type": "vocabulary", "base_word": "talo", "target_form": "" },
      "score": 1,
      "prompt": "talo",
      "english_translations": [],
      "options": [
        { "id": "a", "text": "house / home" },
        { "id": "b", "text": "food / meal" }
      ],
      "correct_option_id": "a"
    }
  ]
}
```

For word-form questions, `target_form` is the stable grammar slot key (for example `nominal:elative`), `prompt` contains the base word and grammar cue, and `english_translations` is empty. The frontend derives a concise English semantic cue for known singular and plural nominal slots from `target_form`, retaining the Finnish question word from `prompt`; this leaves imported content labels and saved queues compatible. Option count varies from 2 to 4.

The batch endpoint does not change card scores. It records the issued questions
for their 24-hour replay window and, after questions are successfully issued,
updates form-introduction fairness and active-path base-introduction cadence.
It does not persist the frontend queue.

### `POST /api/practice/sentence-break`

Request `{}`. The endpoint reads the 30 most recently practised current cards
at score 3, resolves both vocabulary cards and word-form cards to their Finnish
surfaces, and returns up to five distinct imported sentences containing one of
those surfaces. It uses weighted random sampling: short sentences with more
mastered tracked families and recent anchor surfaces are favored; one or two
known-but-unmastered families are allowed, while three or more are strongly
deprioritized. Untracked tokens are neutral. It includes ordered English
translations. Stale progress rows are ignored.

```json
{
  "sentences": [
    { "finnish": "Talossa asun.", "english_translations": ["I live in the house."] }
  ]
}
```

The endpoint always returns `kind: "sentences"` and the ordinary translated
sentence payload. Long-form Finnish reading is available only through the
separate Reading library after its associated learning path unlocks it.

### `POST /api/practice/word-connections/next`

Returns `{ "connection": null }` when no optional connection is due, otherwise
one group with its title, type, and mastered-source relationships including the
related word's dictionary meanings. `POST /api/practice/word-connections/{key}/prompted`
records an accepted or declined invitation for the current user.

### `GET /api/content-health`

Returns a read-only audit of the current content database. Query parameters are
`category` (`missing_profiles`, `base_without_sentences`,
`under_supported_forms`, or `untracked_sentences`), `offset`, and a maximum
`limit` of 50. Every response includes summary counts and one paginated finding
category. Findings include a `priority_reason` and are ranked first by focus
requests, then latest practice for the base word, then frequency rank. Untracked
sentences use frequency-list coverage, commonness, and token count. The audit
uses exact case-insensitive matching and is rendered in full by the pipeline's
import report. It reads matching current progress rows only to rank findings;
it never writes progress.

Learning-path readiness is also administrator-only. It evaluates each path's
member base words and only grammar families that can eventually open under that
path's thresholds and five-compatible-word gate. It reports missing profiles,
base words without a sentence, blocked families, and reachable forms with fewer
than two sentences. Findings are advisory and appear under a per-path heading
in the import report as well as a dedicated Content Health tab. The pipeline persists
both global Content Health and path-readiness snapshots in content SQLite; the
browser never recomputes sentence/form coverage. APIs apply focus-word and
recent-practice ranking to the stored global findings for the requesting admin,
loading only the requested category alongside grouped summary counts.
After a code upgrade that adds these snapshot tables, rerun the pipeline before
opening Content Health.

### `POST /api/answers`

Request:

```json
{
  "attempt_id": "client-generated-uuid",
  "question_id": "server-issued-uuid",
  "selected_option_id": "b"
}
```

`POST /api/quiz/batch` records the card, options, and correct option in the signed-in learner's progress database, then omits the correct option from the browser payload. An issued question expires after 24 hours. The answer endpoint accepts only a question ID, selected option ID, and idempotent attempt ID; it validates that the selection belongs to the unexpired issued question, grades it server-side, and prevents a different second submission for that question. Logout clears outstanding issued questions.

Response:

```json
{ "correct": false, "score_before": 2, "score_after": 1, "mastered": false, "correct_option_id": "a" }
```

If network submission fails, keep the answered card and pending `attempt_id` locally; retry the same attempt instead of advancing or silently losing progress.

### `POST /api/cards/reset`

Request `{ "card": { "type": "vocabulary", "base_word": "talo", "target_form": "" } }`.

Response `{ "score": 0 }`. Reset only the specified card, retain its practice history.
The practice UI asks for browser confirmation before sending this request.

## 8. Frontend state and persistence

### Routes

- `/`: home with daily practice activity, streak, learning-path next steps, and
  **Start Practicing**.
- `/practice`: current question, queue progress bar, mastery icon, clickable options, immediate grading, confirmed reset mastery after answer, contextual reading breaks, **Next**, and navigation home.

### Queue model

Store locally (e.g. `localStorage` under a versioned key):

```ts
type SavedPracticeState = {
  schemaVersion: 17;
  contentRevision: string;
  queue: QuizQuestion[];
  capacity: number;
  quizzesSinceSentenceBreak: number;
  nextSentenceBreakAt: number;
  readingBreak?: { kind: 'sentences'; ... };
  wordConnection?: { key: string; title: string; relationships: ...; invitation: boolean };
  pathSetCompletionNotice?: { path_key: string; set_key: string; ... };
  currentAnswer?: {
    questionId: string;
    selectedOptionId: string;
    attemptId: string;
    submitted: boolean;
    result?: { correct: boolean; scoreAfter: number };
  };
};
```

- On `/practice` load, restore and validate saved queue. If missing, malformed, or incompatible, discard it and request a new batch.
- Persist queue updates after fetching, answering, resetting, and clicking Next. The browser queue is backed by server-issued answer data rather than a backend queue endpoint.
- Click an option once; lock all options while grading/submitting. On successful backend response, highlight selected/correct options and update icon. Show reset button and enable Next.
- Next removes the current question and moves to the next one. Never remove a question before a successful answer submission.
- After a randomly selected 3–10 completed quizzes, request a contextual
  reading break. Persist a returned break until its **Next** is clicked; an
  empty or failed response skips the break and schedules another interval.
- After an ordinary answer, ask the backend whether a source-mastery-gated
  word-connection exposure is due. An invitation takes priority over a reading
  break for that transition; declining or completing it leaves the ordinary
  queue and reading-break counters intact.
- Before optional connection and reading interludes, check whether the active
  path's current set has an unacknowledged completion milestone. Dismissing it
  preserves the queue; advancing clears the saved queue and loads the newly
  active set's context.
- Earlier queue schemas are discarded and replaced with a fresh queue.
- When remaining queue count is **<= 3**, request a new batch and append unique card keys not already in the queue. Prevent concurrent replenishment requests.
- If backend returns zero questions, show a friendly empty-state message and a Retry button rather than an endless request loop.
- A returning learner sees the same unanswered questions, options, and sentence choices while their issued questions remain within their 24-hour lifetime. If a card was already answered but Next was not pressed, restore the feedback state rather than resubmitting the answer. Expired queues are discarded and replaced.
- A normal content import creates a new opaque revision in `content_metadata`; dry runs leave the current content database and revision untouched. On `/practice` load, fetch `/api/content-version` before restoring a queue. If its saved revision is absent or different, clear that queue and generate a new batch. This does not affect progress.

### Progress bar

Define queue capacity as the queue length immediately after the most recent append, and show `remaining / capacity`. On Next it decreases; after append it refills. Persist capacity with the queue to avoid jumping on reload. This is a UI convention to implement the agreed refill behavior; no session-completion screen.

## 9. Local development and configuration

Example `.env`:

```dotenv
QUIZ_BATCH_SIZE=20
CARD_SCORE_COOLDOWN_MINUTES=15
CONTENT_DB_PATH=data/content.sqlite
USER_DB_PATH=data/users.sqlite
API_HOST=127.0.0.1
API_PORT=8000
```

Root `npm run dev` launches `uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000` and `vite --host 127.0.0.1` via `concurrently` (or equivalent). Document one-time Python/npm dependency installation in README. Vite proxies `/api` to `http://127.0.0.1:8000`.

If content database is missing, show a clear instruction to run the terminal pipeline rather than crashing without explanation. Backend should initialize progress database without modifying content database.

## 10. Testing requirements

**Pipeline:** exact delimiters, blank/comment lines, malformed-line reporting, multiple files, Kaikki index creation/reuse, canonical and alternative form selection, deduplication/translation merging, dry-run never touching existing content DB, normal-run atomic replacement, progress DB untouched.

**Sentence matcher:** case-insensitive matching, Finnish accented letters, punctuation boundaries, no substring matches, all repeated occurrences blanked, missing matches excluded.

**Mastery:** every transition in the score table, score-3 permanence, reset, persistence across content rebuild, idempotent retries, last-practiced updates.

**Batch selection:** all five example cases above, no redistribution, max five new cards, never-practiced first, least-recently-practiced order, no duplicates within batch, eligibility gates, mixed card types.

**Frontend:** restore exact queue after refresh, refill at <=3, no duplicate cards appended, one answer submission per attempt, Next-only removal, restore answered-but-not-advanced state, fallback on corrupt local state, empty batches, home navigation, progress bar behavior.

## 11. Delivery and scope boundaries

Required: working local pipeline, two databases, FastAPI service, two React routes, tests for core algorithms, `npm run dev`, and short README. No accounts, Docker, cloud hosting, AI generation, grammar teaching, keyboard shortcuts, settings UI, or import button.

## 12. Scale note: thousands of Tatoeba sentences

The content-only `sentence_tokens(token_casefold, sentence_id)` index is populated on every import for recommendations and score-3 contextual reinforcement. It is not a sentence-to-word-form association.

## 13. Open implementation decisions (do not silently invent product behavior)

1. **Non-20 batch rounding:** Proposed `floor(0.7N)` and remainder for score-3 quota; confirm if needed.
2. **Question grading trust:** Local MVP can submit selected/correct option IDs as above; later deployment needs server-verifiable answer integrity.
3. **Queue duplicate exhaustion:** If new batches repeatedly overlap the frontend queue, filter duplicates and allow an undersized queue; avoid infinite retries. The backend does not track frontend queue state.
4. **Sentence import scale:** Start with direct sentence scans; add a token index if Tatoeba corpus size causes unacceptable latency.

These are technical proposals, not changes to the confirmed PRD. All other behavior is governed by the agreed requirements.
