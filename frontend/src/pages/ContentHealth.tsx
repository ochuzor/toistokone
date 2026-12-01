import { useEffect, useState } from 'react'

import { fetchContentHealth, fetchLearningPathReadiness, fetchLearningPathReadinessDetail, type ContentHealthCategory, type ContentHealthFinding, type ContentHealthSummary, type LearningPathReadinessDetail, type LearningPathReadinessSummary } from '../lib/api'

const categories: { key: ContentHealthCategory; label: string; empty: string }[] = [
  { key: 'missing_profiles', label: 'No grammar profile', empty: 'Every dictionary entry has generated grammar forms.' },
  { key: 'base_without_sentences', label: 'Base words without sentences', empty: 'Every base word has sentence support.' },
  { key: 'under_supported_forms', label: 'Forms with fewer than two sentences', empty: 'Every generated form has at least two supporting sentences.' },
  { key: 'untracked_sentences', label: 'Untracked sentences', empty: 'Every imported sentence contains tracked vocabulary or a generated form.' },
]

function renderFormGroups(findings: ContentHealthFinding[]) {
  const groups = new Map<string, ContentHealthFinding[]>()
  for (const finding of findings) {
    const baseWord = finding.base_word ?? ''
    groups.set(baseWord, [...(groups.get(baseWord) ?? []), finding])
  }
  return [...groups].map(([baseWord, forms]) => <li key={baseWord} className="health-form-group">
    <strong>{baseWord}</strong>
    <ul>
      {forms.map((finding, index) => <li key={`${finding.form}-${finding.prompt_label}-${index}`}>
        <strong>{finding.form}</strong>
        <small>{finding.prompt_label} · {finding.sentence_count} supporting sentence{finding.sentence_count === 1 ? '' : 's'}</small>
        <small>{finding.priority_reason}</small>
      </li>)}
    </ul>
  </li>)
}

function renderFinding(category: ContentHealthCategory, finding: ContentHealthFinding) {
  if (category === 'untracked_sentences') return <><strong>{finding.finnish}</strong>{finding.english_translations?.map((translation) => <small key={translation}>{translation}</small>)}<small>{finding.priority_reason}</small></>
  return <><strong>{finding.word}</strong><small>{finding.priority_reason}</small></>
}

export default function ContentHealth() {
  const [view, setView] = useState<'global' | 'paths'>('global')
  const [category, setCategory] = useState<ContentHealthCategory>('missing_profiles')
  const [summary, setSummary] = useState<ContentHealthSummary | null>(null)
  const [findings, setFindings] = useState<ContentHealthFinding[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [pathReadiness, setPathReadiness] = useState<LearningPathReadinessSummary[]>([])
  const [selectedPath, setSelectedPath] = useState<LearningPathReadinessDetail | null>(null)
  const [readinessLoading, setReadinessLoading] = useState(false)

  const load = async (nextCategory: ContentHealthCategory, offset = 0) => {
    setLoading(true)
    setError(null)
    try {
      const response = await fetchContentHealth(nextCategory, offset)
      setSummary(response.summary)
      setTotal(response.total)
      setFindings((previous) => offset ? [...previous, ...response.findings] : response.findings)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Unable to load content health.')
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { if (view === 'global') void load(category) }, [category, view])
  useEffect(() => {
    if (view !== 'paths' || pathReadiness.length > 0) return
    setReadinessLoading(true)
    void fetchLearningPathReadiness().then((paths) => {
      setPathReadiness(paths)
      if (paths[0]) return fetchLearningPathReadinessDetail(paths[0].key).then(setSelectedPath)
    }).catch((caught) => setError(caught instanceof Error ? caught.message : 'Unable to load learning-path readiness.')).finally(() => setReadinessLoading(false))
  }, [view, pathReadiness.length])
  const selected = categories.find((item) => item.key === category)!

  return <section className="card health-card">
    <p className="eyebrow">Content health</p>
    <h1>Review your learning content</h1>
    <p className="notice">Findings are shown in priority order: focus words, recent practice, frequency, and sentence simplicity.</p>
    {error ? <p className="error" role="alert">{error}</p> : <>
      <div className="health-summary" aria-label="Content health summary">{categories.map((item) => <button className={`health-summary-item${view === 'global' && category === item.key ? ' active' : ''}`} key={item.key} onClick={() => { setView('global'); setCategory(item.key) }}><strong>{summary?.[item.key] ?? '–'}</strong><span>{item.label}</span></button>)}<button className={`health-summary-item${view === 'paths' ? ' active' : ''}`} onClick={() => setView('paths')}><strong>→</strong><span>Learning path readiness</span></button></div>
      {view === 'global' && <section aria-live="polite" aria-label={selected.label}>
        <p className="notice">{loading ? 'Loading findings…' : `${total} finding${total === 1 ? '' : 's'}`}</p>
        {!loading && findings.length === 0 ? <p>{selected.empty}</p> : <ul className="health-list">{category === 'under_supported_forms' ? renderFormGroups(findings) : findings.map((finding, index) => <li key={`${category}-${index}`}>{renderFinding(category, finding)}</li>)}</ul>}
        {!loading && findings.length < total && <button className="button" onClick={() => void load(category, findings.length)}>Show more</button>}
      </section>}
      {view === 'paths' && <section className="path-readiness" aria-labelledby="path-readiness-heading">
        <p className="eyebrow">Learning path readiness</p><h2 id="path-readiness-heading">Check path support before learners start</h2>
        {readinessLoading ? <p className="notice">Loading path readiness…</p> : <><div className="path-readiness-list">{pathReadiness.map((path) => <button className={selectedPath?.key === path.key ? 'active' : ''} key={path.key} onClick={() => void fetchLearningPathReadinessDetail(path.key).then(setSelectedPath)} type="button"><strong>{path.title}</strong><span>{path.warning_count} warning{path.warning_count === 1 ? '' : 's'}</span></button>)}</div>
        {selectedPath && <div className="path-readiness-detail">
          <p>Reachable grammar families: {selectedPath.reachable_families.join(', ') || 'none'}.</p>
          {selectedPath.missing_profiles.length > 0 && <p><strong>Missing grammar profiles:</strong> {selectedPath.missing_profiles.join(', ')}.</p>}
          {selectedPath.base_without_sentences.length > 0 && <p><strong>Base words without sentences:</strong> {selectedPath.base_without_sentences.join(', ')}.</p>}
          {selectedPath.blocked_families.length > 0 && <ul>{selectedPath.blocked_families.map(([family, count]) => <li key={family}>{family}: {count} of 5 compatible words</li>)}</ul>}
          {selectedPath.under_supported_forms.length > 0 && <ul>{renderFormGroups(selectedPath.under_supported_forms)}</ul>}
          {selectedPath.warning_count === 0 && <p>This path has support for every reachable card.</p>}
        </div>}</>}
      </section>}
    </>}
  </section>
}
