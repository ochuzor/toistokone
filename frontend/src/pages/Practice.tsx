import { Fragment, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'

import { acknowledgePathSetCompletion, continueActiveLearningPath, fetchBatch, fetchContentVersion, fetchLearningJourney, fetchLearningSets, fetchPathSetCompletionNotice, fetchSentenceBreak, fetchWordGraph, markGrammarGuideSeen, markLearningLandmarkSeen, type GrammarGuideSummary, type LearningJourneySummary, type PathSetCompletionNotice, type PracticeReadingBreak, type QuizQuestion, type WordGraphNode, resetMastery, submitAnswer } from '../lib/api'
import { automaticGuidance, guidanceKey, landmarkReminders, onDemandGuidance, type HelpGuidanceItem } from '../lib/guidance'
import { englishNominalCue } from '../lib/nominalCues'
import { cardKey, clearPracticeState, loadPracticeState, randomSentenceBreakInterval, savePracticeState, type SavedAnswer } from '../lib/queue'

function masteryIcon(score: number): string { return ['○', '◔', '◑', '✓'][score] ?? '○' }
function masteryLabel(score: number): string { return ['Not started', 'One correct answer', 'Two correct answers', 'Mastered'][score] ?? 'Not started' }

function splitNominalPrompt(prompt: string): { formName: string; questionCue: string | null } {
  const match = /^(.*?)\s*\(([^()]+)\)$/.exec(prompt)
  return match ? { formName: match[1], questionCue: match[2] } : { formName: prompt, questionCue: null }
}

function verbTenseLabel(targetForm: string): string | null {
  if (targetForm === 'verb:present-passive') return 'Present passive · passiivi'
  if (targetForm.startsWith('verb:negative-present-')) return 'Present negative · kielteinen (do not)'
  if (targetForm.startsWith('verb:negative-past-')) return 'Past negative · kielteinen imperfekti (did not)'
  if (targetForm.startsWith('verb:present-')) return 'Present tense · preesens'
  if (targetForm.startsWith('verb:past-')) return 'Past tense · imperfekti'
  if (targetForm.startsWith('verb:conditional-')) return 'Conditional · konditionaali (would / could)'
  return null
}

function inlineMarkdown(text: string) {
  return text.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/).filter(Boolean).map((part, index) => {
    if (part.startsWith('**')) return <strong key={index}>{part.slice(2, -2)}</strong>
    if (part.startsWith('*')) return <em key={index}>{part.slice(1, -1)}</em>
    return <Fragment key={index}>{part}</Fragment>
  })
}

function sentenceNoteBody(markdown: string) {
  return markdown.split('\n\n').filter(Boolean).map((block, index) => block.startsWith('## ')
    ? <h3 key={index}>{block.slice(3)}</h3>
    : <p key={index}>{inlineMarkdown(block)}</p>)
}

export default function Practice() {
  const [queue, setQueue] = useState<QuizQuestion[]>([])
  const [capacity, setCapacity] = useState(0)
  const [answer, setAnswer] = useState<SavedAnswer | null>(null)
  const [contentRevision, setContentRevision] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [refillError, setRefillError] = useState<string | null>(null)
  const [queueNotice, setQueueNotice] = useState<string | null>(null)
  const [quizzesSinceSentenceBreak, setQuizzesSinceSentenceBreak] = useState(0)
  const [nextSentenceBreakAt, setNextSentenceBreakAt] = useState(randomSentenceBreakInterval)
  const [readingBreak, setReadingBreak] = useState<PracticeReadingBreak | null>(null)
  const [pathSetCompletionNotice, setPathSetCompletionNotice] = useState<PathSetCompletionNotice | null>(null)
  const [loadingReadingBreak, setLoadingReadingBreak] = useState(false)
  const [activeLearningSet, setActiveLearningSet] = useState<string | null>(null)
  const [journey, setJourney] = useState<LearningJourneySummary | null>(null)
  const [acknowledgedGuidanceKeys, setAcknowledgedGuidanceKeys] = useState<Set<string>>(() => new Set())
  const [questionHelpOpen, setQuestionHelpOpen] = useState(false)
  const [selectedQuestionHelpKey, setSelectedQuestionHelpKey] = useState<string | null>(null)
  const [introducedGuidanceQuestionId, setIntroducedGuidanceQuestionId] = useState<string | null>(null)
  const [sentenceGuideHelpOpen, setSentenceGuideHelpOpen] = useState(false)
  const [selectedSentenceHelpKey, setSelectedSentenceHelpKey] = useState<string | null>(null)
  const [activeSentenceHelpItems, setActiveSentenceHelpItems] = useState<HelpGuidanceItem[]>([])
  const [journeyHelpOpen, setJourneyHelpOpen] = useState(false)
  const [wordGraph, setWordGraph] = useState<WordGraphNode | null>(null)
  const [wordGraphHistory, setWordGraphHistory] = useState<WordGraphNode[]>([])
  const [wordGraphOpen, setWordGraphOpen] = useState(false)
  const [wordGraphLoading, setWordGraphLoading] = useState(false)
  const [wordGraphError, setWordGraphError] = useState<string | null>(null)
  const refillInFlight = useRef(false)
  const initialLoadInFlight = useRef(false)
  const initializationInFlight = useRef(false)
  const resumePendingAnswer = useRef(false)
  const requestedQueues = useRef(new Set<string>())
  const current = queue[0]
  const result = answer?.result
  const score = result?.score_after ?? current?.score ?? 0
  const correctOption = current && result ? current.options.find((option) => option.id === result.correct_option_id) : null
  const completedClozeSentence = current?.card.type === 'word_form' && current.hint === null && correctOption && current.prompt.includes('____')
    ? current.prompt.split('____').join(correctOption.text)
    : null
  const isNominalPrompt = current?.card.type === 'word_form' && (current.card.target_form.startsWith('nominal:') || current.card.target_form.startsWith('nominal-plural:')) && !!current.hint
  const isPassivePrompt = current?.card.type === 'word_form' && current.card.target_form === 'verb:present-passive' && !!current.hint
  const isAdjectiveComparisonPrompt = current?.card.type === 'word_form' && current.card.target_form.startsWith('adjective:') && !!current.hint
  const nominalPrompt = isNominalPrompt && current ? splitNominalPrompt(current.prompt) : null
  const nominalEnglishCue = current && isNominalPrompt ? englishNominalCue(current.card.target_form) : null
  const tenseLabel = current?.card.type === 'word_form' && current.hint ? verbTenseLabel(current.card.target_form) : null
  const grammarGuides = current?.grammar_guides ?? []
  const questionSources = { guides: grammarGuides, notes: current?.sentence_notes ?? [], landmarks: current?.learning_landmarks ?? [] }
  const questionHelpItems = onDemandGuidance(current?.guidance, questionSources)
  const automaticQuestionGuidance = automaticGuidance(current?.guidance, questionSources, acknowledgedGuidanceKeys)
  const selectedQuestionHelp = questionHelpItems.find((item) => `${item.source}:${item.key}` === selectedQuestionHelpKey) ?? (questionHelpItems.length === 1 ? questionHelpItems[0] : null)
  const landmarkLinks = landmarkReminders(current?.guidance, questionSources)
  const automaticLandmark = automaticQuestionGuidance?.source === 'landmark' ? automaticQuestionGuidance.landmark : null
  const automaticGuide = automaticQuestionGuidance?.source === 'guide' ? automaticQuestionGuidance.guide : null
  const showLandmarkIntro = !!automaticLandmark && !answer && introducedGuidanceQuestionId !== current?.question_id
  const showGuideIntro = !!automaticGuide && !answer && introducedGuidanceQuestionId !== current?.question_id
  const sentenceGuides: GrammarGuideSummary[] = readingBreak?.kind === 'sentences'
    ? Array.from(new Map(readingBreak.sentences.flatMap((sentence) => sentence.grammar_guides).map((guide) => [guide.key, guide])).values())
    : []
  const automaticSentenceItem = automaticGuidance(readingBreak?.guidance, { guides: sentenceGuides, notes: [] }, acknowledgedGuidanceKeys)
  const automaticSentenceGuide = automaticSentenceItem?.source === 'guide' ? automaticSentenceItem.guide : null
  const selectedSentenceHelp = activeSentenceHelpItems.find((item) => `${item.source}:${item.key}` === selectedSentenceHelpKey) ?? (activeSentenceHelpItems.length === 1 ? activeSentenceHelpItems[0] : null)

  useEffect(() => {
    setQuestionHelpOpen(false)
    setSelectedQuestionHelpKey(null)
    setIntroducedGuidanceQuestionId(null)
    setJourneyHelpOpen(false)
    setWordGraph(null)
    setWordGraphHistory([])
    setWordGraphOpen(false)
    setWordGraphError(null)
  }, [current?.question_id])

  useEffect(() => {
    if (contentRevision && (queue.length || readingBreak || pathSetCompletionNotice)) savePracticeState({ schemaVersion: 20, contentRevision, queue, capacity: Math.max(capacity, queue.length), quizzesSinceSentenceBreak, nextSentenceBreakAt, ...(answer ? { currentAnswer: answer } : {}), ...(readingBreak ? { readingBreak } : {}), ...(pathSetCompletionNotice ? { pathSetCompletionNotice } : {}) })
    else if (!loading) clearPracticeState()
  }, [answer, capacity, contentRevision, loading, nextSentenceBreakAt, queue, quizzesSinceSentenceBreak, readingBreak, pathSetCompletionNotice])

  const loadInitialBatch = async (refreshed = false) => {
    if (initialLoadInFlight.current) return
    initialLoadInFlight.current = true
    setLoading(true)
    setError(null)
    try {
      const batch = await fetchBatch()
      void fetchLearningJourney().then(setJourney).catch(() => setJourney(null))
      setQueue(batch)
      setCapacity(batch.length)
      setAnswer(null)
      setQuizzesSinceSentenceBreak(0)
      setNextSentenceBreakAt(randomSentenceBreakInterval())
      setReadingBreak(null)
      setPathSetCompletionNotice(null)
      setQueueNotice(refreshed ? 'Practice content was updated, so a fresh queue was loaded.' : null)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Unable to load practice cards.')
    } finally {
      initialLoadInFlight.current = false
      setLoading(false)
    }
  }

  const initializePractice = async () => {
    if (initializationInFlight.current) return
    initializationInFlight.current = true
    setLoading(true)
    setError(null)
    try {
      const { practice_context_revision } = await fetchContentVersion()
      setContentRevision(practice_context_revision)
      const saved = loadPracticeState()
      const savedQueueExpired = saved?.queue.some((question) => Date.parse(question.expires_at) <= Date.now()) ?? false
      if (saved && !savedQueueExpired && saved.contentRevision === practice_context_revision && (saved.queue.length || saved.readingBreak || saved.pathSetCompletionNotice)) {
        setQueue(saved.queue)
        setCapacity(saved.capacity)
        setAnswer(saved.currentAnswer ?? null)
        setQuizzesSinceSentenceBreak(saved.quizzesSinceSentenceBreak)
        setNextSentenceBreakAt(saved.nextSentenceBreakAt)
        setReadingBreak(saved.readingBreak ?? null)
        setPathSetCompletionNotice(saved.pathSetCompletionNotice ?? null)
        resumePendingAnswer.current = !!saved.currentAnswer && !saved.currentAnswer.submitted
        setQueueNotice(null)
        setLoading(false)
      } else {
        const hadSavedQueue = localStorage.getItem('toistokone.practice-queue.v1') !== null
        clearPracticeState()
        await loadInitialBatch(hadSavedQueue)
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Unable to verify practice content.')
      setLoading(false)
    } finally {
      initializationInFlight.current = false
    }
  }

  useEffect(() => { void initializePractice() }, [])
  useEffect(() => {
    void fetchLearningSets().then((learningSets) => setActiveLearningSet(learningSets.find((learningSet) => learningSet.active)?.title ?? null)).catch(() => setActiveLearningSet(null))
    void fetchLearningJourney().then(setJourney).catch(() => setJourney(null))
  }, [])

  const submitPendingAnswer = async (question: QuizQuestion, pending: SavedAnswer) => {
    setError(null)
    try {
      const response = await submitAnswer(question.question_id, pending.selectedOptionId, pending.attemptId)
      setAnswer({ ...pending, submitted: true, result: response })
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Unable to save your answer. Retry to keep this card.') }
  }

  useEffect(() => {
    if (resumePendingAnswer.current && current && answer && answer.questionId === current.question_id && !answer.submitted) {
      resumePendingAnswer.current = false
      void submitPendingAnswer(current, answer)
    }
  }, [answer, current])

  useEffect(() => {
    if (!queue.length || queue.length > 3 || refillInFlight.current) return
    const signature = queue.map(cardKey).sort().join('|')
    if (requestedQueues.current.has(signature)) return
    requestedQueues.current.add(signature)
    refillInFlight.current = true
    void fetchBatch().then((batch) => {
      void fetchLearningJourney().then(setJourney).catch(() => setJourney(null))
      setQueue((remaining) => {
        const existing = new Set(remaining.map(cardKey))
        const additions = batch.filter((question) => !existing.has(cardKey(question)))
        if (additions.length) {
          setCapacity(remaining.length + additions.length)
          setRefillError(null)
          return [...remaining, ...additions]
        }
        setRefillError('No additional cards are available right now.')
        return remaining
      })
    }).catch((caught) => setRefillError(caught instanceof Error ? caught.message : 'Unable to load more cards.')).finally(() => { refillInFlight.current = false })
  }, [queue])

  const chooseOption = (optionId: string) => {
    if (!current || answer) return
    const pending: SavedAnswer = { questionId: current.question_id, selectedOptionId: optionId, attemptId: crypto.randomUUID(), submitted: false }
    setAnswer(pending)
    if (contentRevision) savePracticeState({ schemaVersion: 20, contentRevision, queue, capacity, quizzesSinceSentenceBreak, nextSentenceBreakAt, currentAnswer: pending, ...(readingBreak ? { readingBreak } : {}), ...(pathSetCompletionNotice ? { pathSetCompletionNotice } : {}) })
    void submitPendingAnswer(current, pending)
  }

  const reset = async () => {
    if (!current || !result) return
    if (!window.confirm('Reset mastery for this card? Its score will return to 0.')) return
    try {
      const response = await resetMastery(current.card)
      setAnswer((previous) => previous?.result ? { ...previous, result: { ...previous.result, score_after: response.score, mastered: false } } : previous)
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Unable to reset mastery.') }
  }

  const continueGrammarGuide = async () => {
    if (!automaticGuide || !current) return
    try {
      await markGrammarGuideSeen(automaticGuide.key)
      setAcknowledgedGuidanceKeys((keys) => new Set(keys).add(guidanceKey({ source: 'guide', key: automaticGuide.key })))
      setIntroducedGuidanceQuestionId(current.question_id)
      setQueue((questions) => questions.map((question) => ({
        ...question,
        grammar_guides: question.grammar_guides.map((guide) => guide.key === automaticGuide.key ? { ...guide, seen: true } : guide),
      })))
      setError(null)
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Unable to save that you read this guide.') }
  }
  const continueSentenceGuide = async () => {
    if (!automaticSentenceGuide) return
    try {
      await markGrammarGuideSeen(automaticSentenceGuide.key)
      setAcknowledgedGuidanceKeys((keys) => new Set(keys).add(guidanceKey({ source: 'guide', key: automaticSentenceGuide.key })))
      setReadingBreak((previous) => previous?.kind === 'sentences' ? {
        ...previous,
        sentences: previous.sentences.map((sentence) => ({
          ...sentence,
          grammar_guides: sentence.grammar_guides.map((guide) => guide.key === automaticSentenceGuide.key ? { ...guide, seen: true } : guide),
        })),
      } : previous)
      setError(null)
    } catch (caught) { setError(caught instanceof Error ? caught.message : 'Unable to save that you read this guide.') }
  }
  const continueLandmark = async () => {
    if (!automaticLandmark || !current) return
    try { await markLearningLandmarkSeen(automaticLandmark.key); setAcknowledgedGuidanceKeys((keys) => new Set(keys).add(guidanceKey({ source: 'landmark', key: automaticLandmark.key }))); setIntroducedGuidanceQuestionId(current.question_id); setQueue((items) => items.map((question) => ({ ...question, learning_landmarks: question.learning_landmarks.map((item) => item.key === automaticLandmark.key ? { ...item, seen: true } : item) }))); setError(null) }
    catch (caught) { setError(caught instanceof Error ? caught.message : 'Unable to save that you read this introduction.') }
  }

  const openWordGraph = async (source: string) => {
    setWordGraphOpen(true)
    setWordGraphLoading(true)
    setWordGraphError(null)
    try {
      setWordGraph(await fetchWordGraph(source))
      setWordGraphHistory([])
    } catch (caught) {
      setWordGraphError(caught instanceof Error ? caught.message : 'Unable to load this word map.')
    } finally {
      setWordGraphLoading(false)
    }
  }

  const navigateWordGraph = async (surface: string) => {
    if (!wordGraph) return
    setWordGraphLoading(true)
    setWordGraphError(null)
    try {
      const nextNode = await fetchWordGraph(surface)
      setWordGraphHistory((history) => [...history, wordGraph])
      setWordGraph(nextNode)
    } catch (caught) {
      setWordGraphError(caught instanceof Error ? caught.message : 'Unable to load this word map.')
    } finally {
      setWordGraphLoading(false)
    }
  }

  const closeWordGraph = () => {
    setWordGraphOpen(false)
    setWordGraph(null)
    setWordGraphHistory([])
    setWordGraphError(null)
  }

  const goBackInWordGraph = () => {
    setWordGraphHistory((history) => {
      const previous = history[history.length - 1]
      if (previous) setWordGraph(previous)
      return history.slice(0, -1)
    })
  }

  const wordGraphDialog = wordGraphOpen && <div className="grammar-guide-dialog-backdrop" role="presentation" onClick={closeWordGraph}><section aria-labelledby="word-graph-title" aria-modal="true" className="grammar-guide-dialog word-graph-dialog" onClick={(event) => event.stopPropagation()} role="dialog"><button aria-label="Close word map" className="grammar-guide-close" onClick={closeWordGraph} type="button">×</button><p className="eyebrow">Word map</p>{wordGraphLoading ? <p>Loading word connections…</p> : wordGraphError ? <p className="error" role="alert">{wordGraphError}</p> : wordGraph ? <><h2 className="sr-only" id="word-graph-title">Word connections for {wordGraph.finnish}</h2><div className="word-graph-tree"><div className="word-graph-root"><span>Starting word</span><strong>{wordGraph.finnish}</strong></div><ul className="word-graph-branches">{wordGraph.children.map((child) => <li key={child.finnish}><article className="word-graph-child">{child.navigable ? <button aria-label={`Explore connections from ${child.finnish}`} onClick={() => void navigateWordGraph(child.finnish)} type="button"><strong>{child.finnish}</strong><span aria-hidden="true">→</span><small>Explore connections</small></button> : <strong>{child.finnish}</strong>}{child.meanings.length > 0 && <small>{child.meanings.join(' / ')}</small>}</article></li>)}</ul></div>{wordGraphHistory.length > 0 && <button className="text-button" onClick={goBackInWordGraph} type="button">Back to {wordGraphHistory[wordGraphHistory.length - 1].finnish}</button>}</> : null}</section></div>

  const dismissPathSetCompletion = async () => {
    if (!pathSetCompletionNotice) return
    try {
      await acknowledgePathSetCompletion(pathSetCompletionNotice.path_key, pathSetCompletionNotice.set_key)
      setPathSetCompletionNotice(null)
      setError(null)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Unable to save this learning-set milestone.')
    }
  }

  const continuePathAfterSetCompletion = async () => {
    if (!pathSetCompletionNotice?.next_set_key) return
    try {
      await acknowledgePathSetCompletion(pathSetCompletionNotice.path_key, pathSetCompletionNotice.set_key)
      await continueActiveLearningPath()
      clearPracticeState()
      setPathSetCompletionNotice(null)
      const learningSets = await fetchLearningSets()
      setActiveLearningSet(learningSets.find((learningSet) => learningSet.active)?.title ?? null)
      await initializePractice()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Unable to continue this learning path.')
    }
  }

  const next = async () => {
    if (readingBreak) {
      setReadingBreak(null)
      setQuizzesSinceSentenceBreak(0)
      setNextSentenceBreakAt(randomSentenceBreakInterval())
      return
    }
    if (!answer?.submitted || loadingReadingBreak) return
    setQueue((remaining) => remaining.slice(1))
    setAnswer(null)
    setError(null)
    const completedSentenceQuizzes = quizzesSinceSentenceBreak + 1
    setQuizzesSinceSentenceBreak(completedSentenceQuizzes)
    setLoadingReadingBreak(true)
    try {
      const completionNotice = await fetchPathSetCompletionNotice()
      if (completionNotice) {
        setPathSetCompletionNotice(completionNotice)
        return
      }
    } catch {
      setQueueNotice('A learning-set milestone could not be loaded; practice will continue normally.')
    } finally {
      setLoadingReadingBreak(false)
    }
    const sentenceDue = completedSentenceQuizzes >= nextSentenceBreakAt
    if (!sentenceDue) {
      return
    }
    setLoadingReadingBreak(true)
    try {
      const response = await fetchSentenceBreak()
      if (response.sentences.length) {
        setReadingBreak(response)
      } else {
        setQuizzesSinceSentenceBreak(0)
        setNextSentenceBreakAt(randomSentenceBreakInterval())
      }
    } catch {
      setQuizzesSinceSentenceBreak(0)
      setNextSentenceBreakAt(randomSentenceBreakInterval())
      setQueueNotice('A reading break could not be loaded; practice will continue normally.')
    } finally {
      setLoadingReadingBreak(false)
    }
  }

  if (loading) return <section className="card"><p>Loading practice cards…</p></section>
  if (error && !current) return <section className="card"><h1>Practice is unavailable</h1><p role="alert">{error}</p><button className="button" onClick={() => void initializePractice()}>Retry</button></section>
  if (loadingReadingBreak) return <section className="card practice-card"><p className="eyebrow">Reading break</p><p>Preparing reading practice…</p></section>
  if (pathSetCompletionNotice) return <section className="card practice-card path-set-completion-break">
    <p className="eyebrow">Learning milestone</p>
    <h1>{pathSetCompletionNotice.set_title} is complete</h1>
    <p>You have reached the path’s base-word goal for this set. The next set is ready whenever you are.</p>
    {error && <p className="error" role="alert">{error}</p>}
    <div className="grammar-guide-actions">{pathSetCompletionNotice.next_set_title ? <><button className="text-button" onClick={() => void dismissPathSetCompletion()} type="button">Keep practising</button><button className="button" onClick={() => void continuePathAfterSetCompletion()} type="button">Continue to {pathSetCompletionNotice.next_set_title}</button></> : <button className="button" onClick={() => void dismissPathSetCompletion()} type="button">Keep practising</button>}</div>
  </section>
  if (readingBreak?.kind === 'sentences') return <section className="card practice-card sentence-break">
    {automaticSentenceGuide ? <section className="grammar-guide-intro">
      <p className="eyebrow">Reading tip</p>
      <h1>{automaticSentenceGuide.title}</h1>
      <p>{automaticSentenceGuide.summary}</p>
      <div className="grammar-guide-examples">{automaticSentenceGuide.examples.map((example) => <p key={example.finnish}><strong>{example.finnish}</strong><span>{example.english}</span></p>)}</div>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="grammar-guide-actions"><Link className="text-button" to={`/grammar-guides/${automaticSentenceGuide.key}`}>Learn more</Link><button className="button" onClick={() => void continueSentenceGuide()}>Continue to sentences</button></div>
    </section> : <>
      <p className="eyebrow">Reading break</p>
      <h1>Read these sentences</h1>
      <div className="sentence-list">{readingBreak.sentences.map((sentence) => {
        const helpItems = onDemandGuidance(sentence.guidance, { guides: sentence.grammar_guides, notes: sentence.sentence_notes })
        return <article className="practice-sentence" key={sentence.finnish}><div className="practice-sentence-heading"><p>{sentence.graph_segments.map((segment, index) => segment.word_graph_source ? <button aria-label={`View word map for ${segment.word_graph_source}`} className="sentence-word-graph-link" key={index} onClick={() => void openWordGraph(segment.word_graph_source!)} type="button">{segment.text}</button> : <Fragment key={index}>{segment.text}</Fragment>)}</p>{helpItems.length > 0 && <button aria-label={helpItems.length === 1 ? `Help: ${helpItems[0].source === 'guide' ? helpItems[0].guide.title : helpItems[0].note.title}` : 'Sentence tips'} className="sentence-guide-help" onClick={() => { setActiveSentenceHelpItems(helpItems); setSelectedSentenceHelpKey(helpItems.length === 1 ? `${helpItems[0].source}:${helpItems[0].key}` : null); setSentenceGuideHelpOpen(true) }} type="button">?</button>}</div>{sentence.english_translations.map((translation) => <small key={translation}>{translation}</small>)}</article>
      })}</div>
      {sentenceGuideHelpOpen && selectedSentenceHelp && <div className="grammar-guide-dialog-backdrop" role="presentation" onClick={() => setSentenceGuideHelpOpen(false)}><section aria-labelledby="sentence-guide-help-title" aria-modal="true" className="grammar-guide-dialog" onClick={(event) => event.stopPropagation()} role="dialog"><button aria-label="Close grammar help" className="grammar-guide-close" onClick={() => setSentenceGuideHelpOpen(false)} type="button">×</button>{selectedSentenceHelp.source === 'guide' ? <><p className="eyebrow">Reading tip</p><h2 id="sentence-guide-help-title">{selectedSentenceHelp.guide.title}</h2><p>{selectedSentenceHelp.guide.summary}</p><div className="grammar-guide-examples">{selectedSentenceHelp.guide.examples.map((example) => <p key={example.finnish}><strong>{example.finnish}</strong><span>{example.english}</span></p>)}</div><Link className="text-button" to={`/grammar-guides/${selectedSentenceHelp.guide.key}`}>Learn more</Link></> : <><p className="eyebrow">Sentence note</p><h2 id="sentence-guide-help-title">{selectedSentenceHelp.note.title}</h2><p>{selectedSentenceHelp.note.summary}</p><div className="grammar-guide-body">{sentenceNoteBody(selectedSentenceHelp.note.details_markdown)}</div><Link className="text-button" to={`/grammar-guides/${selectedSentenceHelp.note.guide_key}`}>Learn more about this grammar</Link></>}</section></div>}
      {sentenceGuideHelpOpen && !selectedSentenceHelp && <div className="grammar-guide-dialog-backdrop" role="presentation" onClick={() => setSentenceGuideHelpOpen(false)}><section aria-labelledby="sentence-guide-help-title" aria-modal="true" className="grammar-guide-dialog" onClick={(event) => event.stopPropagation()} role="dialog"><button aria-label="Close grammar help" className="grammar-guide-close" onClick={() => setSentenceGuideHelpOpen(false)} type="button">×</button><p className="eyebrow">Sentence tips</p><h2 id="sentence-guide-help-title">Helpful reminders</h2><div className="grammar-guide-choice-list">{activeSentenceHelpItems.map((item) => <button key={`${item.source}:${item.key}`} onClick={() => setSelectedSentenceHelpKey(`${item.source}:${item.key}`)} type="button"><strong>{item.source === 'guide' ? item.guide.title : item.note.title}</strong></button>)}</div></section></div>}
      <button className="button next-button" onClick={() => void next()}>Next</button>
    </>}{wordGraphDialog}
  </section>
  if (!current) return <section className="card"><h1>No cards available yet</h1><p>Import content or answer vocabulary cards to unlock word forms.</p><button className="button" onClick={() => void initializePractice()}>Retry</button><Link className="button secondary" to="/">Back home</Link></section>

  return <section className={`card practice-card${answer?.submitted ? ' feedback-visible' : ''}`}>
    <div className="practice-header"><div><p className="eyebrow">Practice</p><p className="queue-progress">{queue.length} card{queue.length === 1 ? '' : 's'} remaining</p></div><span aria-label={masteryLabel(score)} className="mastery-icon" title={masteryLabel(score)}>{masteryIcon(score)}</span></div>
    <div className="progress-track" aria-label="Queue progress"><div className="progress-fill" style={{ width: `${capacity ? queue.length / capacity * 100 : 0}%` }} /></div>
    {activeLearningSet && <p className="active-learning-set">Learning set: {activeLearningSet}{landmarkLinks.length === 1 && <Link aria-label="Open learning note" className="learning-landmark-help" to={`/learning-landmarks/${landmarkLinks[0].key}`}>?</Link>}</p>}
    {journey?.grammar_focus && <p className="active-grammar-focus">Grammar focus: {journey.grammar_focus.label} · {journey.grammar_focus.attempted_cards} / {journey.grammar_focus.target_cards} explored</p>}
    {queueNotice && <p className="notice" role="status">{queueNotice}</p>}
    {showLandmarkIntro ? <section className="grammar-guide-intro">
      <p className="eyebrow">Learning landmark</p><h1>{automaticLandmark.title}</h1><p>{automaticLandmark.summary}</p>
      <div className="grammar-guide-examples">{automaticLandmark.examples.map((example) => <p key={example.finnish}><strong>{example.finnish}</strong><span>{example.english}</span></p>)}</div>
      {error && <p className="error" role="alert">{error}</p>}<div className="grammar-guide-actions"><Link className="text-button" to={`/learning-landmarks/${automaticLandmark.key}`}>Learn more</Link><button className="button" onClick={() => void continueLandmark()}>Continue to question</button></div>
    </section> : showGuideIntro ? <section className="grammar-guide-intro">
      <p className="eyebrow">Grammar tip</p>
      <h1>{automaticGuide.title}</h1>
      <p>{automaticGuide.summary}</p>
      <div className="grammar-guide-examples">{automaticGuide.examples.map((example) => <p key={example.finnish}><strong>{example.finnish}</strong><span>{example.english}</span></p>)}</div>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="grammar-guide-actions"><Link className="text-button" to={`/grammar-guides/${automaticGuide.key}`}>Learn more</Link><button className="button" onClick={() => void continueGrammarGuide()}>Continue to question</button></div>
    </section> : <>
    {current.word_graph_source && <button aria-label={`View word map for ${current.word_graph_source}`} className="word-graph-help" onClick={() => void openWordGraph(current.word_graph_source!)} type="button"><svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="5" cy="5" r="2" /><circle cx="19" cy="5" r="2" /><circle cx="19" cy="19" r="2" /><path d="M7 5h5a5 5 0 0 1 5 5v7" /><path d="M17 10l2-2 2 2" /></svg></button>}
    {questionHelpItems.length > 0 && <button aria-label={questionHelpItems.length === 1 ? `Help: ${questionHelpItems[0].source === 'guide' ? questionHelpItems[0].guide.title : questionHelpItems[0].note.title}` : 'Grammar tips'} className="grammar-guide-help" onClick={() => { setSelectedQuestionHelpKey(questionHelpItems.length === 1 ? `${questionHelpItems[0].source}:${questionHelpItems[0].key}` : null); setQuestionHelpOpen(true) }} type="button">?</button>}
    {nominalPrompt ? <div className="nominal-prompt">
      <p className="nominal-base">{current.hint}</p>
      <p className="nominal-instruction">Choose the <strong>{nominalPrompt.formName}</strong>{(nominalPrompt.questionCue || nominalEnglishCue) && <span>{nominalPrompt.questionCue}{nominalPrompt.questionCue && nominalEnglishCue ? ' ' : ''}{nominalEnglishCue && `(${nominalEnglishCue})`}</span>}</p>
    </div> : isPassivePrompt ? <div className="verb-form-prompt passive-prompt">
      <p className="verb-base"><span>Base form</span>{current.hint}</p>
      <p className="nominal-instruction">Choose the <strong>Passiivi</strong><span>(Let’s… / people generally…)</span></p>
    </div> : isAdjectiveComparisonPrompt ? <div className="nominal-prompt">
      <p className="nominal-base">{current.hint}</p>
      <p className="nominal-instruction">Choose the <strong>{current.prompt}</strong><span>({current.card.target_form === 'adjective:comparative' ? 'more / -er' : 'most / -est'})</span></p>
    </div> : <div className={tenseLabel ? 'form-prompt verb-form-prompt' : current.hint ? 'form-prompt' : undefined}>
      {current.hint && <p className={tenseLabel ? 'verb-base' : 'prompt-hint'}><span>Base form</span>{current.hint}</p>}
      <p className={tenseLabel ? 'prompt verb-person-prompt' : 'prompt'}>{current.prompt}</p>
      {tenseLabel && <p className="verb-tense">{tenseLabel}</p>}
    </div>}
    {completedClozeSentence && <p className="translations completed-cloze-sentence">{completedClozeSentence}</p>}
    {current.english_translations.length > 0 && <p className="translations">{current.english_translations.join(' / ')}</p>}
    <button className="text-button journey-card-help" onClick={() => setJourneyHelpOpen(true)} type="button">Why this card?</button>
    {error && <p className="error" role="alert">{error}</p>}
    {refillError && <p className="notice">{refillError}</p>}
    <div className="options" aria-label="Answer choices">{current.options.map((option) => {
      const isCorrect = result && option.id === result.correct_option_id
      const isSelected = option.id === answer?.selectedOptionId
      const feedbackClass = result ? (isCorrect ? ' correct' : isSelected ? ' incorrect' : ' faded') : ''
      return <button className={`option${feedbackClass}`} disabled={!!answer} key={option.id} onClick={() => chooseOption(option.id)}>{option.text}</button>
    })}</div>
    {answer && <div className="feedback" role="status">{result ? <><p>{result.correct ? 'Correct!' : 'Not quite — the correct answer is highlighted.'}</p><button className="text-button" onClick={() => void reset()}>Reset mastery</button><button className="button next-button" onClick={() => void next()}>Next</button></> : <><p>Saving your answer…</p>{error && <button className="button" onClick={() => void submitPendingAnswer(current, answer)}>Retry submission</button>}</>}</div>}
    {questionHelpOpen && <div className="grammar-guide-dialog-backdrop" role="presentation" onClick={() => setQuestionHelpOpen(false)}><section aria-labelledby="grammar-guide-help-title" aria-modal="true" className="grammar-guide-dialog" onClick={(event) => event.stopPropagation()} role="dialog"><button aria-label="Close grammar help" className="grammar-guide-close" onClick={() => setQuestionHelpOpen(false)} type="button">×</button>{selectedQuestionHelp ? selectedQuestionHelp.source === 'guide' ? <><p className="eyebrow">Grammar tip</p><h2 id="grammar-guide-help-title">{selectedQuestionHelp.guide.title}</h2><p>{selectedQuestionHelp.guide.summary}</p><div className="grammar-guide-examples">{selectedQuestionHelp.guide.examples.map((example) => <p key={example.finnish}><strong>{example.finnish}</strong><span>{example.english}</span></p>)}</div>{questionHelpItems.length > 1 && <button className="text-button" onClick={() => setSelectedQuestionHelpKey(null)} type="button">All grammar tips</button>}<Link className="text-button" to={`/grammar-guides/${selectedQuestionHelp.guide.key}`}>Learn more</Link></> : <><p className="eyebrow">Sentence note</p><h2 id="grammar-guide-help-title">{selectedQuestionHelp.note.title}</h2><p>{selectedQuestionHelp.note.summary}</p><div className="grammar-guide-body">{sentenceNoteBody(selectedQuestionHelp.note.details_markdown)}</div>{questionHelpItems.length > 1 && <button className="text-button" onClick={() => setSelectedQuestionHelpKey(null)} type="button">All grammar tips</button>}<Link className="text-button" to={`/grammar-guides/${selectedQuestionHelp.note.guide_key}`}>Learn more about this grammar</Link></> : <><p className="eyebrow">Grammar tips</p><h2 id="grammar-guide-help-title">Helpful reminders</h2><div className="grammar-guide-choice-list">{questionHelpItems.map((item) => <button key={`${item.source}:${item.key}`} onClick={() => setSelectedQuestionHelpKey(`${item.source}:${item.key}`)} type="button"><strong>{item.source === 'guide' ? item.guide.title : item.note.title}</strong>{item.source === 'guide' && !item.guide.seen && <span>New</span>}</button>)}</div></>}</section></div>}
    {wordGraphDialog}
    {journeyHelpOpen && <div className="grammar-guide-dialog-backdrop" role="presentation" onClick={() => setJourneyHelpOpen(false)}><section aria-labelledby="journey-card-help-title" aria-modal="true" className="grammar-guide-dialog" onClick={(event) => event.stopPropagation()} role="dialog"><button aria-label="Close card explanation" className="grammar-guide-close" onClick={() => setJourneyHelpOpen(false)} type="button">×</button><p className="eyebrow">Learning journey</p><h2 id="journey-card-help-title">Why this card?</h2><p><strong>{current.journey_explanation.mode_label}:</strong> {current.journey_explanation.scope_label}</p><p>{current.journey_explanation.reason}</p></section></div>}
    </>}
  </section>
}
