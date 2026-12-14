import { type CSSProperties, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { fetchLearningJourney, fetchLearningPaths, fetchStats, setActiveLearningPath, type FormProgress, type LearningJourneySummary, type LearningPath, type Stats } from '../lib/api'
import JourneySummary from '../components/JourneySummary'
import PathCompletionSummary from '../components/PathCompletionSummary'

function FormProgressSummary({ progress }: { progress: FormProgress }) {
  const eligibleText = progress.total === 0
    ? 'Eligible curriculum forms: none yet.'
    : `Eligible curriculum forms: ${progress.qualified} / ${progress.total} at score 2+ (${progress.percent}%).`
  const admittedText = progress.introduced_total === 0
    ? 'Admitted to practice: none yet.'
    : `Admitted to practice: ${progress.introduced_qualified} / ${progress.introduced_total} at score 2+ (${progress.introduced_percent}%).`
  return <><p>{admittedText}</p><p>{eligibleText}</p></>
}

export default function Home({ isAdmin }: { isAdmin: boolean }) {
  const [stats, setStats] = useState<Stats | null>(null)
  const [paths, setPaths] = useState<LearningPath[]>([])
  const [journey, setJourney] = useState<LearningJourneySummary | null>(null)
  const [startingSuccessor, setStartingSuccessor] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [pathError, setPathError] = useState<string | null>(null)

  useEffect(() => {
    let ignore = false
    void fetchStats().then((response) => {
      if (!ignore) setStats(response)
    }).catch((caught) => {
      if (!ignore) setError(caught instanceof Error ? caught.message : 'Unable to load progress.')
    })
    void fetchLearningPaths().then((response) => {
      if (!ignore) setPaths(response)
    }).catch((caught) => {
      if (!ignore) setPathError(caught instanceof Error ? caught.message : 'Unable to load learning paths.')
    })
    void fetchLearningJourney().then((response) => {
      if (!ignore) setJourney(response)
    }).catch(() => { if (!ignore) setJourney(null) })
    return () => { ignore = true }
  }, [])

  const startSuccessor = (pathKey: string) => {
    setStartingSuccessor(true)
    setPathError(null)
    void setActiveLearningPath(pathKey)
      .then(() => fetchLearningPaths())
      .then(setPaths)
      .catch((caught) => setPathError(caught instanceof Error ? caught.message : 'Unable to start the next learning path.'))
      .finally(() => setStartingSuccessor(false))
  }

  const activePath = paths.find((path) => path.active)
  const activePathCard = (path: LearningPath) => path.next_step ? <article className="home-learning-path active" key={path.key}>
    <p className="eyebrow">Active learning path</p>
    <h3>{path.active_set_key === path.next_step.key ? `Continue: ${path.next_step.title}` : `Next: ${path.next_step.title}`}</h3>
    <p>Base-vocabulary milestone: {path.next_step.vocabulary.qualified} / {path.next_step.vocabulary.total} at score 2+ ({path.next_step.vocabulary.percent}%)</p>
    <FormProgressSummary progress={path.next_step.word_forms} />
    <Link className="text-button" to={`/learning-paths/${encodeURIComponent(path.key)}`}>Manage path</Link>
  </article> : <article className="home-learning-path complete active" key={path.key}>
    <p className="eyebrow">Active learning path</p>
    <h3>Learning path complete</h3>
    {path.completion_summary ? <PathCompletionSummary summary={path.completion_summary} headingId={`${path.key}-completion-heading`} starting={startingSuccessor} onStartSuccessor={startSuccessor} /> : <><p>{path.sets.mastered} / {path.sets.total} base milestones reached.</p><Link className="text-button" to={`/learning-paths/${encodeURIComponent(path.key)}`}>View path</Link></>}
  </article>

  return (
    <section className="card">
      <p className="eyebrow">ToistoKone</p>
      <h1>Practice Finnish, one repetition at a time.</h1>
      {error ? <p className="error" role="alert">{error}</p> : !stats ? <p>Loading your progress…</p> : <>
        <div className="stats-grid" aria-label="Today’s practice summary">
          <div className="stat"><span>Answers today</span><strong>{stats.activity.today.attempts}</strong></div>
          <div className="stat"><span>Accuracy today</span><strong>{stats.activity.today.accuracy_percent}%</strong></div>
          <div className="stat"><span>Newly mastered</span><strong>{stats.activity.today.newly_mastered}</strong><small>today</small></div>
          <div className="stat overall"><span>Practice streak</span><strong>{stats.activity.streak_days}</strong><small>day{stats.activity.streak_days === 1 ? '' : 's'} in a row</small></div>
        </div>
        {pathError ? <p className="notice">{pathError}</p> : paths.length > 0 && <section className="home-learning-paths" aria-labelledby="learning-path-heading">
          {activePath ? <>
            <div className="activity-heading"><div><p className="eyebrow">Learning path</p><h2 id="learning-path-heading">Continue learning</h2></div></div>
            <div className="home-learning-path-list">{activePathCard(activePath)}</div>
            <Link className="text-button home-learning-paths-link" to="/learning-paths">View all learning paths</Link>
          </> : <>
            <div className="activity-heading"><div><p className="eyebrow">Learning paths</p><h2 id="learning-path-heading">Choose a learning path</h2></div></div>
            <p className="activity-detail">No learning path is active right now.</p>
            <Link className="text-button home-learning-paths-link" to="/learning-paths">View learning paths</Link>
          </>}
        </section>}
        {journey?.mode === 'free_practice' && <JourneySummary journey={journey} />}
        <section className="activity-section" aria-labelledby="activity-heading">
          <div className="activity-heading"><div><p className="eyebrow">Practice history</p><h2 id="activity-heading">Your last 14 days</h2></div></div>
          <p className="activity-detail">{stats.activity.today.score_increases} score increase{stats.activity.today.score_increases === 1 ? '' : 's'} today.</p>
          <div className="activity-trend" aria-label="Attempts over the last 14 days">
            {stats.activity.days.map((day) => {
              const maximum = Math.max(...stats.activity.days.map((item) => item.attempts), 1)
              const height = day.attempts === 0 ? 0 : Math.max(8, day.attempts / maximum * 100)
              const label = new Date(`${day.date}T00:00:00`).toLocaleDateString(undefined, { weekday: 'narrow' })
              return <div className="activity-day" key={day.date} aria-label={`${day.date}: ${day.attempts} answers, ${day.accuracy_percent}% accuracy`}>
                <div className="activity-bar-track"><div className="activity-bar" style={{ height: `${height}%` } as CSSProperties} /></div>
                <small>{label}</small>
              </div>
            })}
          </div>
        </section>
      </>}
      <div className="home-actions">
        <Link className="button" to="/practice">Start Practicing</Link>
        {isAdmin && <Link className="button secondary" to="/recommendations">Word recommendations</Link>}
        <Link className="button secondary" to="/focus-words">Focus class words</Link>
      </div>
    </section>
  )
}
