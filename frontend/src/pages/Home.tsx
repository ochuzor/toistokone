import { type CSSProperties, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'

import { fetchLearningJourney, fetchLearningPaths, fetchStats, setActiveLearningPath, type LearningJourneySummary, type LearningPath, type Stats } from '../lib/api'
import JourneySummary from '../components/JourneySummary'
import PathCompletionSummary from '../components/PathCompletionSummary'

function formProgressText(progress: { total: number; qualified: number; percent: number | null }) {
  return progress.total === 0 ? 'No form cards introduced yet.' : `Form cards: ${progress.qualified} / ${progress.total} at score 2+ (${progress.percent}%)`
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
          <div className="activity-heading"><div><p className="eyebrow">Learning paths</p><h2 id="learning-path-heading">What to work on next</h2></div></div>
          <div className="home-learning-path-list">
            {paths.map((path) => path.next_step ? <article className="home-learning-path" key={path.key}>
              <p className="eyebrow">{path.title}{path.active ? ' · Active path' : ''}</p>
              <h3>{path.active && path.active_set_key === path.next_step.key ? `Current: ${path.next_step.title}` : `Next: ${path.next_step.title}`}</h3>
              <p>Base cards: {path.next_step.vocabulary.qualified} / {path.next_step.vocabulary.total} at score 2+ ({path.next_step.vocabulary.percent}%)</p>
              <p>{formProgressText(path.next_step.word_forms)}</p>
              <Link className="text-button" to={`/learning-paths/${encodeURIComponent(path.key)}`}>{path.active ? 'Manage path' : 'View path'}</Link>
            </article> : <article className="home-learning-path complete" key={path.key}>
              <p className="eyebrow">{path.title}</p>
              <h3>Learning path complete</h3>
              {path.completion_summary ? <PathCompletionSummary summary={path.completion_summary} headingId={`${path.key}-completion-heading`} starting={startingSuccessor} onStartSuccessor={startSuccessor} /> : <><p>{path.sets.mastered} / {path.sets.total} sets completed.</p><Link className="text-button" to={`/learning-paths/${encodeURIComponent(path.key)}`}>View path</Link></>}
            </article>)}
          </div>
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
