import type { GrammarGuideSummary, GuidanceBundle, GuidanceReference, LearningLandmarkSummary, SentenceNote } from './api'

export type GuidanceItem =
  | { source: 'guide'; key: string; guide: GrammarGuideSummary }
  | { source: 'note'; key: string; note: SentenceNote }
  | { source: 'landmark'; key: string; landmark: LearningLandmarkSummary }
export type HelpGuidanceItem = Exclude<GuidanceItem, { source: 'landmark' }>

export type GuidanceSources = {
  guides: GrammarGuideSummary[]
  notes: SentenceNote[]
  landmarks?: LearningLandmarkSummary[]
}

export function guidanceKey(reference: GuidanceReference): string {
  return `${reference.source}:${reference.key}`
}

export function resolveGuidance(reference: GuidanceReference, sources: GuidanceSources): GuidanceItem | null {
  if (reference.source === 'guide') {
    const guide = sources.guides.find((item) => item.key === reference.key)
    return guide ? { source: 'guide', key: reference.key, guide } : null
  }
  if (reference.source === 'note') {
    const note = sources.notes.find((item) => item.key === reference.key)
    return note ? { source: 'note', key: reference.key, note } : null
  }
  const landmark = sources.landmarks?.find((item) => item.key === reference.key)
  return landmark ? { source: 'landmark', key: reference.key, landmark } : null
}

function isSeen(item: GuidanceItem): boolean {
  return item.source === 'note' ? false : item.source === 'guide' ? item.guide.seen : item.landmark.seen
}

export function automaticGuidance(bundle: GuidanceBundle | undefined, sources: GuidanceSources, acknowledged: Set<string>): GuidanceItem | null {
  for (const reference of bundle?.automatic ?? []) {
    const item = resolveGuidance(reference, sources)
    if (item && !isSeen(item) && !acknowledged.has(guidanceKey(reference))) return item
  }
  return null
}

export function onDemandGuidance(bundle: GuidanceBundle | undefined, sources: GuidanceSources): HelpGuidanceItem[] {
  return (bundle?.on_demand ?? []).flatMap((reference) => {
    const item = resolveGuidance(reference, sources)
    return item && item.source !== 'landmark' ? [item] : []
  })
}

export function landmarkReminders(bundle: GuidanceBundle | undefined, sources: GuidanceSources): GuidanceItem[] {
  return (bundle?.landmark_reminders ?? []).flatMap((reference) => {
    const item = resolveGuidance(reference, sources)
    return item?.source === 'landmark' ? [item] : []
  })
}
