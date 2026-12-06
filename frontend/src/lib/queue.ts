import type { AnswerResult, PathSetCompletionNotice, PracticeReadingBreak, PracticeSentence, QuizQuestion, WordConnectionInterlude } from './api'

const STORAGE_KEY = 'toistokone.practice-queue.v1'
let userKey = 'anonymous'
export function setPracticeUser(userId: number | null): void { userKey = userId === null ? 'anonymous' : String(userId) }
function storageKey(): string { return `${STORAGE_KEY}.${userKey}` }

export type SavedAnswer = {
  questionId: string
  selectedOptionId: string
  attemptId: string
  submitted: boolean
  result?: AnswerResult
}

export type SavedPracticeState = {
  schemaVersion: 16
  contentRevision: string
  queue: QuizQuestion[]
  capacity: number
  currentAnswer?: SavedAnswer
  quizzesSinceSentenceBreak: number
  nextSentenceBreakAt: number
  quizzesSincePassageBreak: number
  nextPassageBreakAt: number
  readingBreak?: PracticeReadingBreak & { resetsPassageSchedule: boolean }
  wordConnection?: WordConnectionInterlude & { invitation: boolean }
  pathSetCompletionNotice?: PathSetCompletionNotice
}

type RawSavedPracticeState = Omit<Partial<SavedPracticeState>, 'schemaVersion'> & { schemaVersion?: number }

export function randomSentenceBreakInterval(): number {
  return Math.floor(Math.random() * 8) + 3
}

export function randomPassageBreakInterval(): number {
  return Math.floor(Math.random() * 6) + 20
}

export function cardKey(question: QuizQuestion): string {
  return `${question.card.type}\u0000${question.card.base_word}\u0000${question.card.target_form}`
}

function isQuestion(value: unknown): value is QuizQuestion {
  if (!value || typeof value !== 'object') return false
  const question = value as Partial<QuizQuestion>
  return typeof question.question_id === 'string' && typeof question.expires_at === 'string' && typeof question.prompt === 'string' && Array.isArray(question.options) && Array.isArray(question.english_translations) && Array.isArray(question.grammar_guides) && Array.isArray(question.sentence_notes) && Array.isArray(question.learning_landmarks) && !!question.guidance && Array.isArray(question.guidance.automatic) && Array.isArray(question.guidance.on_demand) && Array.isArray(question.guidance.landmark_reminders) && !!question.journey_explanation && !!question.card
}

function isSentence(value: unknown): value is PracticeSentence {
  if (!value || typeof value !== 'object') return false
  const sentence = value as Partial<PracticeSentence>
  return typeof sentence.finnish === 'string' && Array.isArray(sentence.english_translations) && sentence.english_translations.every((translation) => typeof translation === 'string') && Array.isArray(sentence.grammar_guides) && Array.isArray(sentence.sentence_notes) && !!sentence.guidance && Array.isArray(sentence.guidance.on_demand)
}

function isReadingBreak(value: unknown): value is SavedPracticeState['readingBreak'] {
  if (!value || typeof value !== 'object') return false
  const readingBreak = value as Partial<PracticeReadingBreak & { resetsPassageSchedule: boolean }>
  if (typeof readingBreak.resetsPassageSchedule !== 'boolean') return false
  if (!readingBreak.guidance || !Array.isArray(readingBreak.guidance.automatic) || !Array.isArray(readingBreak.guidance.on_demand) || !Array.isArray(readingBreak.guidance.landmark_reminders)) return false
  if (readingBreak.kind === 'sentences') return Array.isArray(readingBreak.sentences) && readingBreak.sentences.length > 0 && readingBreak.sentences.every(isSentence) && readingBreak.passage === null
  return readingBreak.kind === 'passage' && Array.isArray(readingBreak.sentences) && !!readingBreak.passage && typeof readingBreak.passage.key === 'string' && typeof readingBreak.passage.title === 'string' && Array.isArray(readingBreak.passage.paragraphs) && readingBreak.passage.paragraphs.length > 0 && readingBreak.passage.paragraphs.every((paragraph) => !!paragraph && typeof paragraph === 'object' && (paragraph.heading === null || typeof paragraph.heading === 'string') && typeof paragraph.finnish === 'string')
}

function isWordConnection(value: unknown): value is NonNullable<SavedPracticeState['wordConnection']> {
  if (!value || typeof value !== 'object') return false
  const connection = value as Partial<WordConnectionInterlude & { invitation: boolean }>
  return typeof connection.key === 'string' && typeof connection.title === 'string' && (connection.kind === 'network' || connection.kind === 'pattern') && typeof connection.invitation === 'boolean' && Array.isArray(connection.relationships) && connection.relationships.every((relationship) => !!relationship && typeof relationship === 'object' && typeof relationship.source === 'string' && typeof relationship.target === 'string' && Array.isArray(relationship.meanings) && relationship.meanings.every((meaning) => typeof meaning === 'string'))
}

function isPathSetCompletionNotice(value: unknown): value is PathSetCompletionNotice {
  if (!value || typeof value !== 'object') return false
  const notice = value as Partial<PathSetCompletionNotice>
  return typeof notice.path_key === 'string' && typeof notice.set_key === 'string' && typeof notice.set_title === 'string' && (notice.next_set_key === null || typeof notice.next_set_key === 'string') && (notice.next_set_title === null || typeof notice.next_set_title === 'string')
}

export function loadPracticeState(): SavedPracticeState | null {
  try {
    const raw = localStorage.getItem(storageKey())
    if (!raw) return null
    const saved = JSON.parse(raw) as RawSavedPracticeState
    if (saved.schemaVersion !== 16 || typeof saved.contentRevision !== 'string' || !Array.isArray(saved.queue) || !saved.queue.every(isQuestion) || typeof saved.capacity !== 'number' || saved.capacity < saved.queue.length) return null
    if (saved.currentAnswer && (typeof saved.currentAnswer.questionId !== 'string' || typeof saved.currentAnswer.selectedOptionId !== 'string' || typeof saved.currentAnswer.attemptId !== 'string' || typeof saved.currentAnswer.submitted !== 'boolean' || saved.queue[0]?.question_id !== saved.currentAnswer.questionId)) return null
    if (typeof saved.quizzesSinceSentenceBreak !== 'number' || saved.quizzesSinceSentenceBreak < 0 || !Number.isInteger(saved.quizzesSinceSentenceBreak) || typeof saved.nextSentenceBreakAt !== 'number' || saved.nextSentenceBreakAt < 3 || saved.nextSentenceBreakAt > 10 || !Number.isInteger(saved.nextSentenceBreakAt) || typeof saved.quizzesSincePassageBreak !== 'number' || saved.quizzesSincePassageBreak < 0 || !Number.isInteger(saved.quizzesSincePassageBreak) || typeof saved.nextPassageBreakAt !== 'number' || saved.nextPassageBreakAt < 20 || saved.nextPassageBreakAt > 25 || !Number.isInteger(saved.nextPassageBreakAt) || (saved.readingBreak !== undefined && !isReadingBreak(saved.readingBreak)) || (saved.wordConnection !== undefined && !isWordConnection(saved.wordConnection)) || (saved.pathSetCompletionNotice !== undefined && !isPathSetCompletionNotice(saved.pathSetCompletionNotice))) return null
    return saved as SavedPracticeState
  } catch {
    return null
  }
}

export function savePracticeState(state: SavedPracticeState): void {
  localStorage.setItem(storageKey(), JSON.stringify(state))
}

export function clearPracticeState(): void {
  localStorage.removeItem(storageKey())
  localStorage.removeItem(STORAGE_KEY)
}
