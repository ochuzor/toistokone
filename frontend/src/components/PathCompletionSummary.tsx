import { Link } from 'react-router-dom'

import type { LearningPathCompletionSummary } from '../lib/api'

export default function PathCompletionSummary({ summary, headingId, onStartSuccessor, starting = false }: {
  summary: LearningPathCompletionSummary
  headingId: string
  onStartSuccessor?: (pathKey: string) => void
  starting?: boolean
}) {
  const remainingBase = summary.base_words.total - summary.base_words.qualified
  const remainingForms = summary.word_forms.total - summary.word_forms.qualified

  return <section className="path-completion-summary" aria-labelledby={headingId}>
    <p className="eyebrow">Path complete</p>
    <h3 id={headingId}>You reached this path’s learning target.</h3>
    <p>Base cards at score 2+: {summary.base_words.qualified} / {summary.base_words.total} ({summary.base_words.percent}%). Introduced form cards at score 2+: {summary.word_forms.qualified} / {summary.word_forms.total} ({summary.word_forms.percent ?? 0}%).</p>
    {summary.available_families.length > 0 && <p>Grammar covered: {summary.available_families.map((family) => family.label).join(', ')}.</p>}
    {(remainingBase > 0 || remainingForms > 0) && <p className="notice">{remainingBase + remainingForms} introduced card{remainingBase + remainingForms === 1 ? '' : 's'} remain for continued reinforcement. You do not need to master every card before moving on.</p>}
    {summary.successor ? summary.successor.completed
      ? <Link className="text-button" to={`/learning-paths/${encodeURIComponent(summary.successor.key)}`}>View next path: {summary.successor.title}</Link>
      : onStartSuccessor
        ? <button className="button small-button" disabled={starting} onClick={() => onStartSuccessor(summary.successor!.key)} type="button">Start next path: {summary.successor.title}</button>
        : <Link className="text-button" to={`/learning-paths/${encodeURIComponent(summary.successor.key)}`}>View next path: {summary.successor.title}</Link>
      : <Link className="text-button" to="/learning-paths">Choose another learning path</Link>}
  </section>
}
