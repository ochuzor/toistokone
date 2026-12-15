import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { continueActiveLearningPath, fetchLearningJourney, fetchLearningPath, setActiveLearningPath, type FormProgress, type LearningJourneySummary, type LearningPathDetail } from '../lib/api'
import JourneySummary from '../components/JourneySummary'
import PathCompletionSummary from '../components/PathCompletionSummary'

function progressText(label: string, progress: { qualified: number; total: number; percent: number | null }, emptyText: string) {
  return progress.total === 0 ? `${label}: ${emptyText}` : `${label}: ${progress.qualified} / ${progress.total} at score 2+ (${progress.percent}%)`
}

function FormProgressSummary({ progress }: { progress: FormProgress }) {
  const eligibleText = progress.total === 0
    ? 'Eligible curriculum forms: none yet.'
    : `Eligible curriculum forms: ${progress.qualified} / ${progress.total} at score 2+ (${progress.percent}%).`
  const admittedText = progress.introduced_total === 0
    ? 'Admitted to practice: none yet.'
    : `Admitted to practice: ${progress.introduced_qualified} / ${progress.introduced_total} at score 2+ (${progress.introduced_percent}%).`
  return <><p>{admittedText}</p><p>{eligibleText}</p></>
}

export default function LearningPathDetailPage() {
  const { pathKey = '' } = useParams()
  const [path, setPath] = useState<LearningPathDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [updating, setUpdating] = useState(false)
  const [journey, setJourney] = useState<LearningJourneySummary | null>(null)

  const loadPath = () => {
    setLoading(true)
    setError(null)
    return Promise.all([fetchLearningPath(pathKey), fetchLearningJourney()])
      .then(([detail, summary]) => { setPath(detail); setJourney(summary) })
      .catch((caught) => setError(caught instanceof Error ? caught.message : 'Unable to load this learning path.'))
      .finally(() => setLoading(false))
  }

  useEffect(() => {
    void loadPath()
  }, [pathKey])

  const updatePath = (operation: () => Promise<unknown>) => {
    setUpdating(true)
    setError(null)
    void operation()
      .then(() => loadPath())
      .catch((caught) => setError(caught instanceof Error ? caught.message : 'Unable to update this learning path.'))
      .finally(() => setUpdating(false))
  }

  const nextStep = path?.steps.find((step) => step.state === 'available') ?? null

  return <section className="card learning-path-detail-card">
    <Link className="back-link" to="/learning-paths">← Learning paths</Link>
    {error && <p className="error" role="alert">{error}</p>}
    {loading ? <p>Loading learning path…</p> : path && <>
      <p className="eyebrow">Learning path</p>
      <div className="learning-set-detail-heading">
        <h1>{path.title}</h1>
        {path.active ? <span className="active-set-label">Active{path.completed ? ' · complete' : ''}</span> : path.completed && <span className="active-set-label">Complete</span>}
      </div>
      <p className="notice">Reaching 70% of a set’s base cards unlocks the next set. Form cards are introduced across the released path to build breadth; complete the whole path by reaching 40% of eligible form cards at score 2 or above.</p>
      <div className="learning-path-actions">
        {!path.active && <button type="button" className="button" disabled={updating} onClick={() => updatePath(() => setActiveLearningPath(path.key))}>Start path</button>}
        {path.active && nextStep && nextStep.key !== path.active_set_key && <button type="button" className="button" disabled={updating} onClick={() => updatePath(continueActiveLearningPath)}>Continue to {nextStep.title}</button>}
        {path.active && <button type="button" className="text-button" disabled={updating} onClick={() => updatePath(() => setActiveLearningPath(null))}>Leave path</button>}
      </div>
      {path.completion_summary && <PathCompletionSummary summary={path.completion_summary} headingId={`${path.key}-completion-heading`} starting={updating} onStartSuccessor={(successorKey) => updatePath(() => setActiveLearningPath(successorKey))} />}
      <section aria-label="Path form progress"><FormProgressSummary progress={path.word_forms} /></section>
      {journey?.mode === 'learning_path' && journey.active_path_key === path.key && <JourneySummary journey={journey} />}
      <ol className="learning-path-step-list">
        {path.steps.map((step) => <li className={`learning-path-step ${step.state}`} key={step.key}>
          <div className="learning-path-step-heading">
            <span className="learning-path-step-state">{step.state === 'completed' ? '✓' : step.state === 'available' ? '→' : '·'}</span>
            <div>
              <Link to={`/learning-sets/${encodeURIComponent(step.key)}`}>{step.title}</Link>
              <small>{step.state === 'completed' ? 'Base milestone reached · forms continue in practice' : step.state === 'available' ? 'Next base-vocabulary focus' : 'Upcoming'}</small>
            </div>
          </div>
          <p>{progressText('Base-vocabulary milestone', step.vocabulary, 'no base cards to practise yet')}</p>
          <section aria-label={`${step.title} form progress`}><FormProgressSummary progress={step.word_forms} /></section>
        </li>)}
      </ol>
    </>}
  </section>
}
