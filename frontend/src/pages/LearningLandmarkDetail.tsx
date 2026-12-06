import { Fragment, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { fetchLearningLandmark, type LearningLandmarkDetail } from '../lib/api'

function inlineMarkdown(text: string) {
  return text.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/).filter(Boolean).map((part, index) => {
    if (part.startsWith('**')) return <strong key={index}>{part.slice(2, -2)}</strong>
    if (part.startsWith('*')) return <em key={index}>{part.slice(1, -1)}</em>
    return <Fragment key={index}>{part}</Fragment>
  })
}

function landmarkBody(markdown: string) {
  return markdown.split('\n\n').filter(Boolean).map((block, index) => block.startsWith('## ')
    ? <h2 key={index}>{block.slice(3)}</h2>
    : <p key={index}>{inlineMarkdown(block)}</p>)
}

export default function LearningLandmarkDetailPage() {
  const { landmarkKey = '' } = useParams()
  const [landmark, setLandmark] = useState<LearningLandmarkDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  useEffect(() => { void fetchLearningLandmark(landmarkKey).then(setLandmark).catch((caught) => setError(caught instanceof Error ? caught.message : 'Unable to load this learning note.')) }, [landmarkKey])
  if (error) return <section className="card"><Link className="back-link" to="/practice">Back to practice</Link><p className="error">{error}</p></section>
  if (!landmark) return <section className="card"><p>Loading learning note…</p></section>
  return <section className="card grammar-guide-detail-card"><Link className="back-link" to="/practice">Back to practice</Link><p className="eyebrow">Learning landmark</p><h1>{landmark.title}</h1><p className="grammar-guide-summary">{landmark.summary}</p><div className="grammar-guide-examples">{landmark.examples.map((example) => <p key={example.finnish}><strong>{example.finnish}</strong><span>{example.english}</span></p>)}</div><div className="grammar-guide-body">{landmarkBody(landmark.details_markdown)}</div></section>
}
