import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { fetchLearningLandmark, type LearningLandmarkDetail } from '../lib/api'

export default function LearningLandmarkDetailPage() {
  const { landmarkKey = '' } = useParams()
  const [landmark, setLandmark] = useState<LearningLandmarkDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { void fetchLearningLandmark(landmarkKey).then(setLandmark).catch((caught) => setError(caught instanceof Error ? caught.message : 'Unable to load this learning note.')) }, [landmarkKey])
  if (error) return <section className="card"><Link className="back-link" to="/practice">Back to practice</Link><p className="error">{error}</p></section>
  if (!landmark) return <section className="card"><p>Loading learning note…</p></section>
  return <section className="card grammar-guide-detail-card"><Link className="back-link" to="/practice">Back to practice</Link><p className="eyebrow">Learning landmark</p><h1>{landmark.title}</h1><p className="grammar-guide-summary">{landmark.summary}</p><div className="grammar-guide-examples">{landmark.examples.map((example) => <p key={example.finnish}><strong>{example.finnish}</strong><span>{example.english}</span></p>)}</div>{landmark.details_markdown.split('\n\n').filter(Boolean).map((text) => <p key={text}>{text}</p>)}</section>
}
