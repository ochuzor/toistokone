# ToistoKone

**A full-stack application built through AI-assisted, specification-driven software development.**

ToistoKone is a local-first Finnish vocabulary and word-form practice application built with React, FastAPI, and SQLite.

The primary goal of this project is to demonstrate my approach to **AI-assisted software engineering**: using OpenAI Codex as a coding agent while retaining human ownership of requirements, architectural decisions, implementation approval, and software quality.

Development follows a structured workflow:

1. Define requirements and acceptance criteria.
2. Have Codex investigate the codebase and propose a solution.
3. Review and approve the implementation plan.
4. Implement and verify changes with automated tests and browser testing.
5. Document the results and maintain a traceable change history.

The repository includes the product specifications, architecture documentation, agent instructions, and completed change records to make this process transparent.

## Tech Stack

- **Frontend:** React, Vite
- **Backend:** Python, FastAPI
- **Database:** SQLite
- **AI Coding Agent:** OpenAI Codex
- **Development Tools:** Context7, Playwright MCP, SQLite MCP

## Development Approach

This project follows a lightweight, spec-driven development workflow inspired by approaches such as GitHub's Spec Kit, combining structured specifications, AI-assisted implementation, human review, and automated verification.

- Translating product requirements into technical specifications
- Designing and implementing a full-stack application
- Directing AI coding agents through structured development workflows
- Reviewing and validating AI-generated implementations
- Debugging and regression testing
- Maintaining documentation throughout iterative development

## One-time setup

Use Python 3.11+ and a current Node.js LTS release.

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r backend/requirements.txt
npm install
npm --prefix frontend install
cp .env.example .env
```

## Start development

```bash
npm run dev
```

Open `http://127.0.0.1:5173`. The frontend proxies `/api` requests to the local FastAPI server at `127.0.0.1:8000`.

## Command guide

### Run and verify locally

| Command | Use it for | What it does |
| --- | --- | --- |
| `npm run dev` | Normal local development | Starts the FastAPI backend and Vite frontend together. Stop it with `Ctrl+C`. |
| `npm run test:backend` | Backend verification | Runs the Python unit and integration tests. |
| `npm run test:frontend` | Frontend verification | Builds the frontend production bundle; this is the frontend build check. |
| `scripts/playwright-isolated.sh start` | Safe browser verification | Starts a disposable FastAPI/Vite fixture on ports 8100 and 5273 for Playwright MCP checks. |
| `scripts/playwright-isolated.sh status` | Check browser fixture | Reports whether that isolated environment is healthy. |
| `scripts/playwright-isolated.sh stop` | Clean up browser fixture | Stops only the fixture's own processes and removes its temporary data. |

### Isolated Playwright checks

Use the isolated harness for browser-facing verification rather than the app
you use for normal practice:

```bash
scripts/playwright-isolated.sh start
```

It creates a small deterministic course and user database under `/tmp`, then
starts FastAPI at `127.0.0.1:8100` and Vite at `http://127.0.0.1:5273`. Sign in
as `playwright` with the password `playwright-test-password`. These are
non-sensitive credentials for disposable data only. The harness does not read,
copy, modify, or lock `data/content.sqlite`, `data/users.sqlite`, or your
browser's normal practice storage.

Use a separate Playwright browser context for the fixture. When the check is
finished, clean it up explicitly:

```bash
scripts/playwright-isolated.sh stop
```

The harness refuses to start when its dedicated ports are occupied, and it
never stops unrelated processes.

### Build and review course content

| Command | Use it for | What it does next |
| --- | --- | --- |
| `.venv/bin/python -m backend.pipeline --dry-run` | Checking edited content before an import | Validates inputs and updates `reports/import-report.md` only. It does not replace the content database. |
| `.venv/bin/python -m backend.pipeline` | Applying approved dictionary, sentence, guide, learning-set, or path changes | Rebuilds `data/content.sqlite`, preserves `data/users.sqlite`, and writes `reports/import-report.md`. Restart the app afterwards. |
| `.venv/bin/python -m backend.kaikki_meaning_suggestions --limit 500` | Finding common dictionary-missing Finnish words | Writes frequency-ranked review suggestions and dictionary-ready lines. Review them before copying anything into `dictionary.txt`. |
| `.venv/bin/python -m backend.kaikki_meaning_suggestions --learning-set SET_ID` | Completing a learning set with missing dictionary entries | Writes a set-specific review report, recommends base words for forms, and flags expressions or likely spelling issues for manual review. |
| `.venv/bin/python -m backend.kaikki_meaning_suggestions --words PATH.txt` | Reviewing a hand-picked list of new Finnish words | Writes a report with resolved base forms and copy-ready suggested additions. |
| `.venv/bin/python -m backend.reading_path_generator reading-texts/PATH.md` | Creating a learning path from one Finnish text | Writes a vocabulary-review report first; after every word is in the dictionary, replaces that source's generated path, sets, and unlockable reading text. |
| `.venv/bin/python -m backend.deduplicate_dictionary --apply` | One-time cleanup after accidental duplicate headwords | Backs up and rewrites `dictionary.txt`; rerun the pipeline afterwards. |
| `.venv/bin/python -m backend.tatoeba_extract` | One-time preparation of raw Tatoeba data | Creates a single-word source, three import-ready simple-sentence tiers, and an extraction report. It will not overwrite its outputs unless you add `--force`. |
| `.venv/bin/python -m backend.tildemodel_extract` | Converting downloaded OPUS TildeMODEL files | Creates ignored `sentences/tildemodel.txt` from aligned Finnish and English source files. |
| `.venv/bin/python -m backend.tildemodel_filter` | Selecting simple TildeMODEL sentences | Creates `sentences/tildemodel-simple.txt` and a filter report without altering Tatoeba sources. |

### Accounts and deployment maintenance

| Command | Use it for | What it does |
| --- | --- | --- |
| `.venv/bin/python -m backend.users create USERNAME` | Creating the first owner or another learner | Prompts securely for a password and adds an account to `data/users.sqlite`. |
| `.venv/bin/python -m backend.users reset-password USERNAME` | Resetting a learner password | Prompts securely for a new password. |
| `scripts/backup.sh` | Production-only manual backup | Backs up content, users, and course inputs using VPS-oriented defaults, then removes snapshots older than 14 days. Use the deployed timer for normal daily backups. |

Commands in the course-content section never add suggestions to the dictionary
automatically. Review generated files first, make deliberate source edits, and
then run the pipeline.

## Import content

Edit `dictionary.txt`, `frequency/fi_50k.txt`, `.txt` files directly in
`sentences/` or one folder beneath it. Generated Reading-library sources belong
under `reading-texts/`. The legacy `passages/` folder is preserved but ignored.
Keep the Kaikki Finnish JSONL at
`lexicon/kaikki.org-dictionary-Finnish-words.jsonl`, then build the disposable content
database:

```bash
.venv/bin/python -m backend.pipeline
```

Use `--dry-run` to validate inputs and update only `reports/import-report.md`:

```bash
.venv/bin/python -m backend.pipeline --dry-run
```

The command prints flushed phase updates to the terminal while it works. Long
Kaikki index scans also show approximate percentage updates. When it finishes,
the command points to `reports/import-report.md`, which contains the full report.
Its Markdown headings make long audits navigable from editors such as VS Code.

The pipeline replaces only `data/content.sqlite`; it writes its review output to `reports/import-report.md`. It never modifies `data/users.sqlite`.

### One-time dictionary deduplication

To consolidate repeated Finnish headwords after adding content, run:

```bash
.venv/bin/python -m backend.deduplicate_dictionary --apply
```

The command retains each headword's first position, merges distinct meanings
from later duplicate entries, and saves the original as the ignored
`data/dictionary-before-deduplication.txt`. Run the import pipeline afterwards.

### One-time Tatoeba extraction

To turn the local Tatoeba export into an import-ready sentence source, run this
once:

```bash
.venv/bin/python -m backend.tatoeba_extract
```

It reads `frequency/fi_50k.txt` and `tatoeba/finn-eng.txt`, then writes four
mutually exclusive import-ready files: `sentences/tatoeba-single-word.txt`,
`sentences/tatoeba-very-simple.txt`, `sentences/tatoeba-simple.txt`, and
`sentences/tatoeba-later.txt`, plus `reports/tatoeba-extraction-report.txt`.
Single-word entries contain exactly one Finnish word token and use a listed
frequency form. Very simple sentences have at most six tokens and use only the
top 3,000 frequency forms. Simple sentences have at most eight tokens, use only
the top 8,000 forms, and contain at most one form outside the top 3,000. Later
sentences have at most ten tokens, use only the top 10,000 forms, and contain at
most two forms outside the top 3,000. Missing frequency forms reject a sentence.
Duplicate Finnish sentences are merged with their distinct English translations.
The extractor refuses to overwrite any output unless `--force` is supplied. Use
`--single-output` to access the legacy one-file extractor and its
`--max-tokens`, `--top-rank`, and `--max-rare-tokens` options.

### One-time TildeMODEL filtering

After downloading the aligned OPUS files into `TildeMODEL/`, first convert them
to the normal sentence input format:

```bash
.venv/bin/python -m backend.tildemodel_extract
```

Then filter the raw source with TildeMODEL-specific rules:

```bash
.venv/bin/python -m backend.tildemodel_filter
```

The filter keeps complete, capitalized Finnish sentences of three to twelve
word tokens where every token appears in the top 5,000 frequency forms. It
rejects digits, headings, codes, structural punctuation, all-uppercase
abbreviations, and other obvious administrative or technical fragments. It
writes `sentences/tildemodel-simple.txt` and
`reports/tildemodel-filter-report.md`, refusing to overwrite either unless
`--force` is supplied. The raw download and converted source are ignored by
Git; review the filtered output before including it in a pipeline import.

### Source formats

Use only the exact separators shown below. Blank lines and lines beginning with `#` are ignored; malformed lines are reported and skipped.

```text
# dictionary.txt
talo - house / home

# frequency/fi_50k.txt
on 4061285
ei 2202943

# sentences/lesson-01.txt
Ruokaa on pöydällä. - Food is on the table.

# reading-texts/at-home.md
---
id: at-home
source: Example publication
resolve: taloissa -> talo
---

# Kotona

## Tänään

Olen kotona tänään.

Kotona on rauhallista.
```

Each reading source requires a unique lower-case kebab-case `id`, one `# Title`,
and one or more Finnish paragraphs separated by blank lines. Optional `##`
subheadings apply to the paragraphs that follow them. Run
`backend.reading_path_generator` for the source after its vocabulary has been
reviewed and added to the dictionary; the generated learning path unlocks the
Finnish-only text at 70% base-word mastery.

`source:` is optional provenance retained with the generated reading text for
future use; it is not displayed in the app yet. Use repeatable `resolve:` lines
only when Kaikki cannot safely identify an inflected source token. Each line
uses `resolve: source-token -> dictionary entry`; its target must already exist
in `dictionary.txt`. Numeric dates, web addresses, and capitalized hyphenated
proper-name compounds are automatically excluded from the learning vocabulary.
Known multiword dictionary entries, such as `tänä vuonna`, are matched as one
learning item.

The pipeline first validates the dictionary, learning sets, Kaikki source/index availability, and frequency list; fatal errors write the report and stop before expensive morphology indexing begins. The first successful run builds ignored reusable `data/kaikki-locations.sqlite` and `data/kaikki-forms.sqlite` caches from the Kaikki source. Later ordinary dictionary additions reuse the locator and add only their needed forms; a changed Kaikki source rebuilds both caches. Kaikki generates the configured singular and ordinary plural nominal forms, including plural local cases, plus active affirmative present, past, and conditional verb persons and an affirmative present passive form. Singular nominative is already practised by the vocabulary meaning card. Ordinary plural forms are limited to nouns, adjectives, pronouns/determiners, and numerals, excluding proper names and verb/participle entries. A capitalized entry whose English meaning is identical—for example, `Helsinki - Helsinki`—is forms-only: it has no meaning card and begins form practice from its first usable stage. The six personal pronouns (`minä`, `sinä`, `hän`, `me`, `te`, `he`) also receive accusative cards; pronouns use separate singular and plural case profiles, so `se` and `ne`, for example, receive only their own forms.

### Kaikki meaning suggestions

The command guide above lists both review-only Kaikki modes. The frequency mode
writes `reports/kaikki-meaning-suggestions.md` and its dictionary-ready companion
`reports/kaikki-meaning-suggestions.txt`. Learning-set mode writes the same pair
with `-SET_ID` in the filename. All suggestion files are ignored by Git;
selectively copy approved dictionary-ready lines into `dictionary.txt`, then
run the pipeline.

The first meaning-suggestion run after the Kaikki source changes builds the
ignored `data/kaikki-meanings.sqlite` cache, so it still reads the full Kaikki
file. Later frequency, learning-set, passage, and word-list suggestion runs
reuse it. New base-word requests are resolved from the cache too; only a new
inflected-form or normalized-spelling lookup needs another source scan. Delete
that cache to force a clean rebuild.

Word-list mode accepts any UTF-8 text file with one Finnish word per line; blank
lines and `#` comments are ignored. For example, `--words data/new-words.txt`
writes `reports/word-list-vocabulary-new-words.md`. It resolves usable inflected
forms to base words, keeps existing dictionary entries separate, and reports
ambiguous, unknown, or multi-word lines for manual review. It never edits
`dictionary.txt`; selectively copy approved lines from the report and then run
the pipeline.

## Class accounts

Create the first (owner) account before starting the hosted app with `.venv/bin/python -m backend.users create USERNAME`; the command securely prompts for a password. Create additional learners the same way, or reset a password with `backend.users reset-password USERNAME`. Accounts, sessions, and every learner's isolated progress live in `data/users.sqlite`, while all learners share imported course content. Quiz answers are graded from questions stored for the signed-in learner for 24 hours; signing out clears both that server-side question state and the browser's saved queue.

## VPS deployment

ToistoKone can run on one small Linux VPS behind Caddy. The supplied deployment files assume an application checkout at `/opt/toistokone/current`, a non-root `toistokone` system user, and a public domain. Keep the backend bound to `127.0.0.1`; Caddy serves `frontend/dist`, proxies `/api/*`, and manages HTTPS.

1. Create the `toistokone` user, `/etc/toistokone/toistokone.env`, and `/var/lib/toistokone/backups`; make the environment file root-owned/readable by the service user and the backup directory owned by `toistokone` with mode `700`. Set `APP_ENV=production`, `ALLOWED_HOSTS=your-domain.example`, `CONTENT_DB_PATH`, `USER_DB_PATH`, and `ADMIN_USERNAME=OWNER_USERNAME`. `ADMIN_USERNAME` must already exist and be active; on each startup it becomes the sole administrator. If it is omitted or blank, all in-app administration is disabled. Do not commit this file.
2. Install Python, Node.js, SQLite, and Caddy; create `.venv`, install backend requirements, run `npm --prefix frontend ci`, build the frontend, and run `.venv/bin/python -m backend.pipeline`.
3. Bootstrap the first owner account with `.venv/bin/python -m backend.users create OWNER_USERNAME`.
4. Replace `your-domain.example` in `deploy/Caddyfile`, install the Caddy and systemd unit templates from `deploy/`, then enable `toistokone.service` and `toistokone-backup.timer`.
5. Confirm `https://your-domain.example/api/health` returns `{"status":"ok"}`, sign in, create a learner from **Admin**, and complete that learner's first-password-change flow.

The **Admin** page is visible only to the owner/admin. It creates learner accounts with server-generated temporary passwords, resets them, and deactivates accounts without deleting their progress. A learner must replace a temporary password before using practice features.

The daily timer runs `scripts/backup.sh`, retaining 14 dated snapshots in `/var/lib/toistokone/backups`. Snapshots use SQLite's backup mechanism for `users.sqlite` and content, plus a course-input archive. To restore: stop `toistokone.service`, copy the selected database snapshot and unpack its course-input archive into a staging checkout, verify ownership as `toistokone`, then restart and sign in to verify progress. These backups are on the same VPS; copy snapshots off-server separately if protection from VPS loss is required.

Nominal forms unlock from core forms through singular cases, essive, translative, plural genitive/partitive, then plural inner and outer local cases; personal-pronoun accusatives join the first stage. After base-verb mastery, verb forms unlock in present singular, past singular, present plural, past plural, negative past singular, conditional singular, then negative past plural, conditional plural, and present passive stages. Most stages require two mastered cards; the one-card passive stage requires its card to be mastered. Direct prompts label present (`preesens`), past (`imperfekti`), conditional (`konditionaali`), or present passive (`passiivi`). Score-3 form cards use a matching blanked sentence and translation when available, otherwise they keep the grammar prompt. The report lists unsupported words and alternate valid forms; it selects the first ordinary single-word form. `frequency/fi_50k.txt` is required: every line must contain one word and a positive frequency count, and duplicate words are rejected. Direct-child and one-level-nested `.txt` files under `sentences/` are imported; deeper folders are ignored. Re-running a normal import replaces the disposable content database, so restart `npm run dev` afterward. The app detects that new content revision and refreshes any saved practice queue before showing it; learning history remains in `data/users.sqlite`, so back it up periodically if it matters to you.

### Learning sets

Learning sets connect existing dictionary material into a class week, book unit,
or practical topic. Add direct-child Markdown files under `learning-sets/` and
rerun the pipeline. Each file needs a stable lower-case kebab-case ID, then an
H1 title followed by dictionary headwords:

```md
---
id: at-the-supermarket
---

# At the supermarket

- kauppa
- ruoka
- maksaa
```

Every set needs at least ten words, and every listed word must exist exactly in
`dictionary.txt`; missing, invalid, or conflicting IDs and unknown or duplicate
entries fail the import with a file-and-line diagnostic. The ID—not filename or
title—keeps a set stable across renames. The import report shows
sentence coverage warnings for each set, but missing sentences do not prevent
grammar-prompt practice. Select one imported set on the **Learning sets** page:
it prefers eligible score-0 words and generated forms after explicit focus-word
requests, and adds its surfaces to contextual reading breaks. Reviews, mastery,
and form-unlock stages remain unchanged.

### How new cards enter practice

A card can be eligible without appearing immediately. In an active learning
path below the 60% current-set base-card milestone, each batch reserves one
form-introduction slot, alternating between a current-set form and an overdue
form from the least-admitted earlier released set; within that set, the oldest
overdue form comes first. If the preferred group has none, the other group
fills the slot. At the milestone, each batch reserves two slots: one for a
current-set form and one for an overdue earlier-set form, with the same
fallback. Each reservation reduces score-3 reinforcement by one; the
score-1/2 review quota remains intact. An
active learning path also reserves one slot for a score-0 base word from its
least-covered released set, using the current set to break a tie. When no such
base word remains, that slot returns to score-3 reinforcement. Up to five
score-0 cards may still enter a batch in total. The active learning set and
exact single-word form frequency decide which new form uses the slot (for
example, *on* can precede *olemme*). A form that remains eligible but
unintroduced through three successfully issued batches becomes overdue. In an
active path it receives the earlier-set fairness slot; otherwise, form ranking
uses the ordinary selection rules. Multi-word forms are unranked and equal
ranks remain randomized. The detailed current algorithm is in [the technical
specification](docs/toistokone_technical_spec.md#5-quiz-selection-algorithm).

### Learning paths

Learning paths arrange learning sets into an ordered curriculum. Add direct-child
Markdown files under `learning-paths/`, using stable path and learning-set IDs:

```md
---
id: beginner-class
next-path: intermediate-class
---

# Beginner Finnish class

- classroom-vocabulary-001
- at-the-supermarket
```

The optional `next-path` ID explicitly names the path offered after completion.
The pipeline rejects missing, malformed, or duplicate path IDs; unknown set or
successor IDs; successor cycles; and duplicate set references within one path.
A set may appear in more than one path. A path opens its next set when the prior set has at least 70% of its
meaning cards at score 2 or above. Paths may set one to five increasing
grammar-wave thresholds with `grammar-thresholds: 20, 50, 100`; otherwise the
defaults are `20, 50, 100, 180, 300`. While active, a path limits practice to
its current and completed sets, and opens compatible form families as those
thresholds are reached. The path completes when all sets are released and 40%
of its eligible form cards reach score 2 or above. Paths remain optional:
start one to make its current available set active, then explicitly continue
when that set is complete. Once complete, a path reports its covered base/form
progress and offers its configured successor; it remains active until the learner
starts that successor or leaves for free practice.

Without an active path, free practice opens the same grammar waves globally at
the default thresholds. A selected standalone learning set keeps its usual
new-card priority and unlocks only its members' core form family once 70% of
that set's base cards reach score 2; deeper families are path-guided.

### Grammar guides

Grammar guides are short, imported teaching notes for selected form-card types.
Add direct-child Markdown files under `grammar-guides/` with a stable ID, a
supported form key, a short summary, and at least two Finnish-English examples:

```md
---
id: nominal-allative
form: nominal:allative
summary: The allative often shows direction onto, to, or for something.
example: Laitan kirjan pöydälle. | I put the book onto the table.
example: Annan kynän opettajalle. | I give the pen to the teacher.
---

# Allatiivi

## More detail

Many forms end in `-lle`.
```

Several guide files may use the same supported `form`; practice keeps one `?`
control and offers a guide chooser when more than one applies. Awareness guides
can use a supported `sentence` trigger for a Kaikki-verified contextual pattern.
Use optional comma-separated `requires` guide IDs when a contextual reminder
must wait until its prerequisite guide has been acknowledged.
An awareness guide can also use comma-separated `words` to limit its form
triggers to exact dictionary base words; this is useful for a focused comparison
such as *vuonna* versus *vuodessa* without showing it for every essive or
inessive card.

For a recognition-only pattern in contextual sentences, use `sentence: surfaces`
and a curated comma-separated list of exact tokens. The guide can introduce
once in a matching score-3 cloze or reading break, then remains under `?`:

```md
---
id: emphasis-particle-kin
kind: awareness
sentence: surfaces
surfaces: vieläkin, minäkin, sekin
summary: The small ending -kin adds emphasis.
example: Se vauva nukkuu vieläkin. | That baby is still sleeping, even now.
example: Minäkin opiskelen suomea. | I am studying Finnish too.
---
```

Only the supplied exact tokens match. This deliberately avoids broad suffix
matching, so a lookalike such as *jokin* does not activate the `-kin` guide.

### Sentence grammar notes

For a short explanation tied to one curated sentence, add a direct-child
Markdown file under `sentence-notes/`. The sentence must exactly match an
imported Finnish sentence and the linked guide must exist:

```md
---
id: minka-nait-metsassa
sentence: Minkä sinä näit metsässä?
guide: finnish-objects
summary: Minkä asks “which one?” here.
---

# Minkä or mitä?

This sentence treats the object as one whole, specific thing.
```

Notes are shown through the existing contextual `?` control in reading breaks
and score-3 sentence-cloze cards only after the learner has seen their parent
grammar guide. They do not automatically introduce a guide or alter scoring.

### Word graph

`word-graph.md` is an optional root-level, learner-authored reference map. Each
non-comment line gives one source and its direct children:

```md
auto - auton / autossa / autoon
autossa - autossani / autossasi
```

The pipeline rejects malformed lines, repeated source declarations, duplicate
or self-referential edges, and cycles. Nodes may be arbitrary authored Finnish
text, so forms do not need their own dictionary entries. In Practice, a small
branch icon appears when the current card's exact Finnish surface is a graph
source. It opens a temporary map; navigable children lead deeper, and closing
the map returns to the unchanged quiz. Only exact dictionary nodes show their
stored English meanings.

For a non-quizzed awareness note, use `kind: awareness` and comma-separated
supported form triggers instead of `form`:

```md
---
id: question-particle
kind: awareness
triggers: verb:present-1sg, verb:present-2sg, verb:present-3sg
summary: Add -ko/-kö to make a yes/no question.
example: Haluatko kahvia? | Do you want coffee?
example: Onko tämä hyvä? | Is this good?
---
```

For example, `words: vuosi` limits a guide to form cards whose base word is
*vuosi*. Word-targeted guides may use `requires`; their triggers are unavailable
until every prerequisite has been acknowledged.

The pipeline rejects malformed metadata, duplicate IDs, missing
examples, and unsupported target forms before expensive imports. The first time
a learner encounters a guided form, Practice shows its short guide before the
unchanged queued question. Awareness guides introduce themselves only from a
normal grammar prompt, not a sentence-cloze reinforcement card. A later `?`
opens the same summary and links to its full page. Acknowledging a guide is
stored in `users.sqlite`, independently of card score and attempts. The
current guides include form-specific explanations and awareness notes such as
the relationship between partitive and total objects. The object note appears
on existing Genetiivi, Partitiivi, nominative-plural, and personal-pronoun
accusative cards; it does not add a new card type or change scoring.

Practice delivers teaching material through a shared guidance engine. It shows
at most one automatic introduction before a card: an unseen learning landmark
comes before a form guide, which comes before an eligible awareness guide.
Other applicable guides and sentence notes remain available through `?`.

When the current set in an active learning path reaches its existing 70%
score-2 base-word milestone, Practice shows a one-time completion notice before
reading interludes. Choose **Continue to …** to
activate the next path set and load a fresh queue, or **Keep practising** to
remain in the current set. The app never advances a path automatically.

For spoken-Finnish recognition in reading breaks, maintain the two-column table
in `puhekieli/mappings.md`. Each row maps one standard Finnish surface to one
spoken surface, for example `olen | oon`. These mappings do not create cards or
change accepted answers. If a selected reading-break sentence contains a mapped
spoken surface whose standard counterpart is mastered, the `puhekieli`
awareness guide appears once before the sentences and is later available from
that sentence's `?` control. Mapped spoken surfaces count as tracked in Content
Health.

### Word recommendations

The **Word recommendations** page suggests common three-or-more-character
surface forms that occur in the imported sentences beside your existing
dictionary words or generated grammar forms. Suggestions are frequency-first and show
supporting Finnish-English examples. They are review aids only: add accepted
words manually to `dictionary.txt`, then rerun the pipeline. The app does not
infer lemmas, translations, or word-form trees automatically.

### Content health

The import report includes a content-health audit for dictionary entries without
generated grammar forms, base words without sentence support, form cards with
fewer than two supporting sentences, and imported sentences that do not contain
tracked vocabulary or forms. Findings are prioritized by focus requests, recent
practice, frequency, and sentence simplicity. The **Content health** page presents the same
current-content findings in manageable categories; it is read-only and does not
change quizzes or progress.

## Configuration and v1 limits

`.env` sets `QUIZ_BATCH_SIZE` (default `20`), `CARD_SCORE_COOLDOWN_MINUTES` (default `15`), `APP_ENV` (`development` or `production`), `ALLOWED_HOSTS`, and local content/progress database paths. After a card's score increases, answer attempts continue to be recorded but cannot change that card's score until its cooldown expires. Set `CARD_SCORE_COOLDOWN_MINUTES=0` to disable this delay. ToistoKone supports invite-only local or classroom accounts; ambiguous Kaikki spellings are reported while the first ordinary candidate is selected. Content is imported from your files; the app does not generate or validate sentences.

## Tests

```bash
npm run test:backend
npm run test:frontend
```
