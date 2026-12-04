import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { fetchLearningJourney, fetchLearningSet, setActiveLearningSet, type LearningJourneySummary, type LearningSetDetail } from '../lib/api'
import JourneySummary from '../components/JourneySummary'

function masteryIcon(score: number): string { return ['○', '◔', '◑', '✓'][score] ?? '○' }
function masteryLabel(score: number): string { return ['Not started', 'One correct answer', 'Two correct answers', 'Mastered'][score] ?? 'Not started' }

export default function LearningSetDetailPage() {
  const { setKey = '' } = useParams()
  const [learningSet, setLearningSet] = useState<LearningSetDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [journey, setJourney] = useState<LearningJourneySummary | null>(null)

  const refresh = async () => {
    setLoading(true)
    setError(null)
    try {
      const [detail, summary] = await Promise.all([fetchLearningSet(setKey), fetchLearningJourney()])
      setLearningSet(detail)
      setJourney(summary)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Unable to load this learning set.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { void refresh() }, [setKey])

  const wordScores = learningSet?.words.reduce((counts, word) => {
    counts[word.score] = (counts[word.score] ?? 0) + 1
    return counts
  }, [0, 0, 0, 0]) ?? [0, 0, 0, 0]
  const formProgress = learningSet?.words.reduce(
    (progress, word) => ({ total: progress.total + word.word_forms.total, mastered: progress.mastered + word.word_forms.mastered }),
    { total: 0, mastered: 0 },
  ) ?? { total: 0, mastered: 0 }

  const select = async () => {
    if (!learningSet) return
    if (learningSet.active && !window.confirm('Deactivate this set? It will no longer guide new cards or reading breaks. Your progress will be kept.')) return
    try {
      await setActiveLearningSet(learningSet.active ? null : learningSet.key)
      await refresh()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Unable to update the active learning set.')
    }
  }

  return <section className="card learning-set-detail-card">
    <Link className="back-link" to="/learning-sets">← Learning sets</Link>
    {error && <p className="error" role="alert">{error}</p>}
    {loading ? <p>Loading learning set…</p> : learningSet && <>
      <p className="eyebrow">Learning set</p>
      <div className="learning-set-detail-heading">
        <h1>{learningSet.title}</h1>
        {learningSet.active && <span className="active-set-label">Active</span>}
      </div>
      <p className="notice">Form progress includes only cards introduced by this set’s current curriculum. A form appears after its base word is mastered and its grammar family is open.</p>
      <button className="button small-button" onClick={() => void select()}>{learningSet.active ? 'Deactivate set' : 'Make active'}</button>
      {journey?.mode === 'learning_set' && journey.active_set_key === learningSet.key && <JourneySummary journey={journey} />}
      <section className="learning-set-progress" aria-labelledby="learning-set-progress-heading">
        <p className="eyebrow" id="learning-set-progress-heading">Progress in this set</p>
        <div className="learning-set-progress-grid">
          <div className="learning-set-progress-card">
            <span>Words</span>
            <strong>{wordScores[3]} / {learningSet.words.length}</strong>
            <small>mastered</small>
            <ul aria-label="Word mastery breakdown">
              {wordScores.map((count, score) => <li key={score} title={masteryLabel(score)}><span>{masteryIcon(score)}</span>{count}</li>)}
            </ul>
          </div>
          <div className="learning-set-progress-card">
            <span>Introduced form cards</span>
            {formProgress.total === 0 ? <strong className="learning-set-no-forms">No form cards introduced yet</strong> : <>
              <strong>{formProgress.mastered} / {formProgress.total}</strong>
              <small>mastered</small>
            </>}
          </div>
        </div>
      </section>
      <ul className="learning-set-word-list">
        {learningSet.words.map((word) => <li key={word.finnish}>
          <span aria-label={masteryLabel(word.score)} className="learning-set-mastery-icon" title={masteryLabel(word.score)}>{masteryIcon(word.score)}</span>
          <div>
            <strong>{word.finnish}</strong>
            <span>{word.meanings.join(' / ')}</span>
            <small>{word.word_forms.total === 0 ? 'No form cards introduced yet' : `${word.word_forms.mastered} / ${word.word_forms.total} introduced forms mastered`}</small>
          </div>
        </li>)}
      </ul>
    </>}
  </section>
}
