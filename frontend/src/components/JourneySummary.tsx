import type { LearningJourneySummary } from '../lib/api'

export default function JourneySummary({ journey }: { journey: LearningJourneySummary }) {
  const waitingForCompatibility = journey.families.filter((family) => family.state === 'waiting_for_compatible_words')
  const next = journey.next_threshold === null
    ? waitingForCompatibility.length > 0
      ? 'All score thresholds are reached. Some grammar families still need enough compatible score-2 words.'
      : 'All configured grammar waves are open.'
    : `${journey.remaining_score_two_words ?? 0} more base word${journey.remaining_score_two_words === 1 ? '' : 's'} at score 2+ opens the next wave at ${journey.next_threshold}.`

  return <details className="journey-summary">
    <summary>How your learning journey works</summary>
    <div className="journey-summary-body">
      <p><strong>{journey.mode_label}:</strong> {journey.scope_label}</p>
      <p>Base words at score 2+: {journey.base_words.qualified} / {journey.base_words.total} ({journey.base_words.percent}%).</p>
      {journey.grammar_focus && <p><strong>Grammar focus:</strong> {journey.grammar_focus.label} · {journey.grammar_focus.attempted_cards} / {journey.grammar_focus.target_cards} explored{journey.grammar_focus.ready_to_advance ? ' · the next batch will move on.' : ''}</p>}
      <p>{next}</p>
      {journey.available_families.length > 0 && <><h3>Open grammar families</h3><ul>{journey.available_families.map((family) => <li key={family.key}>{family.label}</li>)}</ul></>}
      {waitingForCompatibility.length > 0 && <><h3>Waiting for compatible words</h3><ul>{waitingForCompatibility.map((family) => <li key={family.key}>{family.label} ({family.compatible_words} of 5 compatible score-2 words)</li>)}</ul></>}
    </div>
  </details>
}
