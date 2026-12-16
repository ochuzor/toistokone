
# ToistoKone — Improvement Backlog

## Next

## Later

- [ ] Add user-scoped reporting and suppression for unsuitable score-3 cloze
  sentence/form pairings.
  - Store a report independently of rebuilt content and exclude only that exact
    form-card/sentence pairing for the reporting user.
  - Provide immediate Undo; consider a future admin review workflow for
    repeatedly reported pairings.
- [ ] Explore an optional learner-facing Journey hierarchy above learning paths.
  - A Journey orders paths from beginner material onward; paths continue to
    order learning sets, and a set remains the unit that introduces vocabulary
    and forms.
  - A completed or sufficiently familiar set may unlock a short related Finnish
    reading; a completed path may unlock a longer capstone reading.
  - Readings should remain optional, permanently available once unlocked, and
    should reinforce progress rather than block it.
  - Consider presenting these combined units as lessons/modules to learners,
    while preserving the underlying set/path mechanics and a browsable Reading
    library.
  - Decide later whether a set reading unlocks at its existing score-2
    completion threshold or at a separate “ready to read” threshold, and how
    Journey progress and optional branching should work.

## Completed
- [x] Add a targeted `viedä` / `tuoda` direction-of-movement awareness guide
- [x] Replace per-set form admission with path-wide grammar coverage
- [x] Distribute overdue form admission fairly across earlier path sets
- [x] Balance current-set form admission with overdue forms from earlier path sets
- [x] Clarify singular and plural partitive objects in Finnish-object guidance
- [x] Accelerate active-path form admission after base-vocabulary progress
- [x] Add contextual `etsiä` elative location guidance
- [x] Open authored word maps directly from sentence breaks
- [x] Render the Practice word map as a connected branching tree
- [x] Add a dedicated strict filter for formal OPUS TildeMODEL sentence pairs
- [x] Cache Kaikki meaning suggestions across all suggestion modes
- [x] Add contextual sentence notes for `ketä`, `kukaan`, and `ketään`
- [x] Add a reusable isolated Playwright browser harness
- [x] Add a recognition-only, sentence-aware `-kin` emphasis guide
- [x] Add an authored, on-demand word graph to Practice
- [x] Accelerate multiword Content Health support matching
- [x] Make reading-path generation handle fixed phrases, source overrides, and non-vocabulary text
- [x] Retire automatic passage breaks in favor of learning-path-unlocked Reading texts
- [x] Split single-word Tatoeba entries from sentence tiers
- [x] Split Tatoeba extraction into strict simple-sentence tiers
- [x] Guarantee gradual base-vocabulary coverage in active learning paths
- [x] Filter learning-set words by mastery level
- [x] Add a word-targeted `vuosi` time-expression grammar guide
- [x] Notify learners in Practice when an active learning-path set is complete
- [x] Retire optional word-connection exposure interludes
- [x] Consolidate practice guidance delivery behind a guidance engine
- [x] Add fairness scheduling for newly available form cards
- [x] Reserve a new-form introduction slot in practice batches
- [x] Document the current new-card admission and ranking behavior
- [x] Add prerequisite-gated contextual grammar guidance for negative conditional, passive, and imperative patterns
- [x] Add dedicated negative past-tense verb cards
- [x] Add a mastery snapshot to learning-set detail pages
- [x] Support one-level nested sentence source folders
- [x] Align learning-set form progress with active learning-path curriculum
- [x] Centralize generated reports in an ignored reports folder
- [x] Restrict question-particle guidance to contextual question sentences
- [x] Generate reviewable Kaikki dictionary suggestions from an arbitrary word list
- [x] Generate reviewable Kaikki vocabulary suggestions for individual passages
- [x] Add prerequisite-gated, Markdown-authored sentence grammar notes
- [x] Add occasional familiarity-unlocked Finnish passage reading breaks
- [x] Refine partitive and elative verb-pattern guidance around `sitä` and `siitä`
- [x] Avoid repeated Content Health priority work during imports and category requests
- [x] Avoid full Kaikki source scans for ordinary dictionary additions
- [x] Reuse sentence-support indexing throughout content imports
- [x] Add a task-oriented README command guide
- [x] Explain nominative versus partitive predicatives after `olla`
- [x] Generate learning-set-focused Kaikki meaning suggestions
- [x] Add Oma Suomi 1 Chapter 2 spoken-Finnish landmark guidance
- [x] Correct path readiness membership and give it a dedicated Content Health tab
- [x] Persist Content Health findings during content imports
- [x] Add path-level content readiness diagnostics
- [x] Add learning-path completion recaps and Markdown-defined successor transitions
- [x] Add a learner-facing journey view and per-card availability explanations
- [x] Add recognition-only puhekieli guidance to contextual reading breaks
- [x] Consolidate accounts and learner progress into one SQLite user database
- [x] Reframe progress reports around practice activity and introduced curriculum cards
- [x] Add an awareness guide for Finnish partitive and total objects
- [x] Introduce the learning journey engine for path, standalone-set, and free-range progression
- [x] Recognize `-ko/-kö` question-particle surfaces in Content Health
- [x] Count Kaikki-verified possessive forms as tracked Content Health surfaces
- [x] Recognize Kaikki-verified singular and plural imperative commands across dictionary verbs
- [x] Add Kaikki-verified possessive-suffix awareness guidance
- [x] Add present-tense negative verb constructions and grammar guide
- [x] Consolidate duplicate dictionary headwords without losing meanings
- [x] Add VPS deployment readiness with class administration and daily backups
- [x] Add invite-only multi-user practice with independent learner progress
- [x] Generate reviewable Kaikki meaning suggestions for dictionary words not yet entered manually
- [x] Add awareness-only guides for common partitive- and elative-governing verbs
- [x] Add an affirmative-singular imperative awareness guide
- [x] Add path and learning-set landmark guides to provide lightweight course narration during practice
- [x] Add an awareness-only `-ko/-kö` question-particle grammar guide
- [x] Support multiple contextual grammar guides from one practice-card help control
- [x] Make learning-path activation optional while keeping free practice available
- [x] Add comparative and superlative adjective cards and guides
- [x] Add present passive verb cards and grammar guide
- [x] Add ordinary plural local-case cards and grammar guides
- [x] Add singular Translatiivi cards and grammar guide
- [x] Add an Essiivi grammar guide
- [x] Add English semantic cues to nominal form prompts
- [x] Complete the Inessiivi, Elatiivi, and Illatiivi grammar-guide trio
- [x] Add early Genetiivi, Partitiivi, and Inessiivi grammar guides
- [x] Add unobtrusive grammar guides for newly encountered form types
- [x] Show each learning path's next step on Home
- [x] Emphasize base verbs in verb-form prompts
- [x] Add Markdown learning paths with live progression
- [x] Show words and progress within each learning set
- [x] Render the content import report as navigable Markdown
- [x] Prevent duplicate displayed vocabulary answer options
- [x] Require stable explicit IDs for learning sets
- [x] Validate fatal pipeline input errors before expensive imports
- [x] Add Markdown learning sets to guide new-card and sentence selection
- [x] Add conditional verb and essive nominal cards
- [x] Show progress while importing content
- [x] Stage nominal form introduction by case group
- [x] Make present and past verb prompts unambiguous
- [x] Stage verb-form introduction by tense and person
- [x] Add active affirmative past-tense verb cards
- [x] Prioritize content-health findings by current learning relevance
- [x] Add outer local-case grammar cards
- [x] Add content-health report and browser view
- [x] Rank contextual reading-break sentences by mastery
- [x] Polish all pages for mobile practice
- [x] Support forms-only capitalized dictionary entries
- [x] Add POS-gated plural-genitive form cards
- [x] Add contextual sentence reading breaks to practice
- [x] Confirm mastery resets before changing a card score
- [x] Add plural-partitive form cards for common nominals
- [x] Add personal-pronoun accusative form cards
- [x] Remove redundant singular-nominative form cards
- [x] Refresh stale practice queues after content imports
- [x] Correct singular and plural pronoun paradigms
- [x] Clarify standard word-form quiz prompts
- [x] Polish the frontend shell and navigation
- [x] Add one-time focus word requests
- [x] Implement ToistoKone v1
- [x] Align documentation references and queue replenishment behavior
- [x] Add a configurable card-score cooldown
- [x] Add mastery-aware sentence selection
- [x] Add hierarchical word-form trees
- [x] Report missing word-form roots and reject cycles
- [x] Report forms with insufficient practice sentences
- [x] Filter Tatoeba sentences using frequency and length
- [x] Batch content database imports
- [x] Add contextual frequency-based word recommendations
- [x] Prioritize frequency-ranked new vocabulary in quiz batches
- [x] Clarify incorrect quiz answers
- [x] Exclude word-form questions with only one answer option
- [x] Generate grammar form cards from Kaikki
- [x] Reinforce mastered forms with contextual sentences
- [x] Support Kaikki pronoun-template forms
- [x] Prioritize new quiz cards by contextual relevance
- [x] Diversify new vocabulary within quiz batches
- [x] Prioritize new cards by reinforcement potential
- [x] Normalize recommendation surface forms to lemmas
- [x] Add direct-context learning chains to recommendations and new-card selection
- [x] Add daily practice statistics
- [x] Continue introducing base words from earlier released learning sets
- [x] Close SQLite connections deterministically
- [x] Generate unlockable reading paths from Finnish texts
- [x] Add nominative plural grammar cards
- [x] Optimize the practice screen for mobile
- [x] Exclude known normalized recommendations and prioritize new forms by frequency
- [x] Keep active learning paths on one persistent grammar focus at a time
