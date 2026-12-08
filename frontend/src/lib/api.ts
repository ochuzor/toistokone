export type CardReference = {
  type: 'vocabulary' | 'word_form'
  base_word: string
  target_form: string
}
export type CurrentUser = { id: number; username: string; is_admin: boolean; must_change_password: boolean }
export type AdminUser = { id: number; username: string; is_admin: boolean; is_active: boolean; must_change_password: boolean }
export type TemporaryPassword = AdminUser & { temporary_password: string }

export type QuizQuestion = {
  question_id: string
  expires_at: string
  card: CardReference
  score: number
  prompt: string
  hint?: string | null
  english_translations: string[]
  options: { id: string; text: string }[]
  grammar_guides: GrammarGuideSummary[]
  sentence_notes: SentenceNote[]
  learning_landmarks: LearningLandmarkSummary[]
  guidance: GuidanceBundle
  journey_explanation: JourneyCardExplanation
}

export type JourneyCardExplanation = {
  mode_label: string
  scope_label: string
  role: 'new' | 'review' | 'reinforcement' | 'focus'
  reason: string
}

export type GrammarGuideSummary = {
  key: string
  kind: 'form' | 'awareness'
  title: string
  summary: string
  examples: { finnish: string; english: string }[]
  seen: boolean
  sentence_specific: boolean
}

export type GrammarGuideDetail = GrammarGuideSummary & {
  target_forms: string[]
  details_markdown: string
}
export type SentenceNote = {
  key: string
  guide_key: string
  title: string
  summary: string
  details_markdown: string
}
export type LearningLandmarkSummary = { key: string; target_type: 'path' | 'set'; target_key: string; title: string; summary: string; examples: { finnish: string; english: string }[]; seen: boolean }
export type LearningLandmarkDetail = LearningLandmarkSummary & { details_markdown: string }
export type GuidanceReference = { source: 'guide' | 'note' | 'landmark'; key: string }
export type GuidanceBundle = { automatic: GuidanceReference[]; on_demand: GuidanceReference[]; landmark_reminders: GuidanceReference[] }

export type AnswerResult = {
  correct: boolean
  score_before: number
  score_after: number
  mastered: boolean
  correct_option_id: string
}

export type PracticeSentence = {
  finnish: string
  english_translations: string[]
  grammar_guides: GrammarGuideSummary[]
  sentence_notes: SentenceNote[]
  guidance: GuidanceBundle
}

export type ReadingTextSummary = { key: string; title: string; path_key: string; difficulty: number; unlocked: boolean; progress: { total: number; qualified: number; percent: number } }
export type ReadingTextDetail = ReadingTextSummary & { paragraphs: { heading: string | null; finnish: string }[] }

export type WordConnectionInterlude = {
  key: string
  title: string
  kind: 'network' | 'pattern'
  relationships: { source: string; target: string; meanings: string[] }[]
}

export type PathSetCompletionNotice = {
  path_key: string
  set_key: string
  set_title: string
  next_set_key: string | null
  next_set_title: string | null
}

export type PracticeReadingBreak = { kind: 'sentences'; sentences: PracticeSentence[]; guidance: GuidanceBundle }

export type Stats = {
  activity: {
    today: DailyActivity
    days: DailyActivity[]
    streak_days: number
  }
}

export type DailyActivity = {
  date: string
  attempts: number
  correct: number
  accuracy_percent: number
  unique_cards: number
  score_increases: number
  newly_mastered: number
}

export type Recommendation = {
  word: string
  frequency_rank: number
  frequency_count: number
  related_vocabulary_count: number
  observed_forms: string[]
  chain_words: string[]
  examples: { finnish: string; english_translations: string[] }[]
}

export type VocabularyEntry = {
  finnish: string
  meanings: string[]
  score: number
  last_practiced_at: string | null
  focus_requested_at: string | null
}

export type ContentHealthCategory = 'missing_profiles' | 'base_without_sentences' | 'under_supported_forms' | 'untracked_sentences'

export type ContentHealthSummary = Record<ContentHealthCategory, number>

export type ContentHealthFinding = {
  word?: string | null
  base_word?: string | null
  form?: string | null
  prompt_label?: string | null
  sentence_count?: number | null
  finnish?: string | null
  english_translations?: string[] | null
  priority_reason?: string | null
}

export type ContentHealthResponse = {
  summary: ContentHealthSummary
  category: ContentHealthCategory
  offset: number
  total: number
  findings: ContentHealthFinding[]
}

export type LearningPathReadinessSummary = { key: string; title: string; reachable_families: string[]; warning_count: number }
export type LearningPathReadinessDetail = LearningPathReadinessSummary & {
  missing_profiles: string[]
  base_without_sentences: string[]
  blocked_families: [string, number][]
  under_supported_forms: ContentHealthFinding[]
}

export type LearningSet = {
  key: string
  title: string
  words: { total: number; mastered: number }
  word_forms: { total: number; mastered: number }
  active: boolean
}

export type LearningSetDetail = {
  key: string
  title: string
  active: boolean
  words: Array<{
    finnish: string
    meanings: string[]
    score: number
    word_forms: { total: number; mastered: number }
  }>
}

export type LearningPath = {
  key: string
  title: string
  sets: { total: number; mastered: number }
  word_forms: { total: number; qualified: number; percent: number | null }
  completed: boolean
  next_step: LearningPathDetail['steps'][number] | null
  active: boolean
  active_set_key: string | null
  completion_summary: LearningPathCompletionSummary | null
}

export type LearningPathCompletionSummary = {
  base_words: { total: number; qualified: number; percent: number | null }
  word_forms: { total: number; qualified: number; percent: number | null }
  available_families: JourneyFamily[]
  successor: { key: string; title: string; completed: boolean } | null
}

export type LearningPathDetail = {
  key: string
  title: string
  completed: boolean
  word_forms: { total: number; qualified: number; percent: number | null }
  active: boolean
  active_set_key: string | null
  completion_summary: LearningPathCompletionSummary | null
  steps: Array<{
    ordinal: number
    key: string
    title: string
    state: 'completed' | 'available' | 'locked'
    vocabulary: { total: number; qualified: number; percent: number }
    word_forms: { total: number; qualified: number; percent: number | null }
  }>
}

export type JourneyFamily = {
  key: string
  label: string
  state: 'available' | 'waiting_for_wave' | 'waiting_for_compatible_words'
  compatible_words: number
}

export type LearningJourneySummary = {
  mode: 'learning_path' | 'learning_set' | 'free_practice'
  mode_label: string
  scope_label: string
  active_path_key: string | null
  active_set_key: string | null
  base_words: { total: number; qualified: number; percent: number | null }
  available_families: JourneyFamily[]
  next_threshold: number | null
  remaining_score_two_words: number | null
  families: JourneyFamily[]
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options)
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { detail?: string }
    throw new Error(body.detail ?? 'Something went wrong. Please try again.')
  }
  return response.json() as Promise<T>
}
export function fetchCurrentUser(): Promise<CurrentUser> { return request('/api/auth/me') }
export function login(username: string, password: string): Promise<CurrentUser> { return request('/api/auth/login', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username, password }) }) }
export function logout(): Promise<{ logged_out: boolean }> { return request('/api/auth/logout', { method: 'POST' }) }
export function changePassword(currentPassword: string, newPassword: string): Promise<CurrentUser> { return request('/api/auth/change-password', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }) }) }
export async function fetchAdminUsers(): Promise<AdminUser[]> { return (await request<{ users: AdminUser[] }>('/api/admin/users')).users }
export function createAdminUser(username: string): Promise<TemporaryPassword> { return request('/api/admin/users', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ username }) }) }
export function resetAdminUserPassword(userId: number): Promise<TemporaryPassword> { return request(`/api/admin/users/${userId}/reset-password`, { method: 'POST' }) }
export function deactivateAdminUser(userId: number): Promise<AdminUser> { return request(`/api/admin/users/${userId}/deactivate`, { method: 'POST' }) }

export async function fetchBatch(): Promise<QuizQuestion[]> {
  const response = await request<{ questions: QuizQuestion[] }>('/api/quiz/batch', { method: 'POST' })
  return response.questions
}

export function fetchSentenceBreak(): Promise<PracticeReadingBreak> { return request<PracticeReadingBreak>('/api/practice/sentence-break', { method: 'POST' }) }

export async function fetchWordConnectionInterlude(): Promise<WordConnectionInterlude | null> {
  return (await request<{ connection: WordConnectionInterlude | null }>('/api/practice/word-connections/next', { method: 'POST' })).connection
}

export function markWordConnectionPrompted(key: string): Promise<{ prompted: boolean }> {
  return request(`/api/practice/word-connections/${encodeURIComponent(key)}/prompted`, { method: 'POST' })
}

export async function fetchPathSetCompletionNotice(): Promise<PathSetCompletionNotice | null> {
  return (await request<{ notice: PathSetCompletionNotice | null }>('/api/practice/path-set-completion', { method: 'POST' })).notice
}

export function acknowledgePathSetCompletion(pathKey: string, setKey: string): Promise<{ acknowledged: boolean }> {
  return request(`/api/practice/path-set-completion/${encodeURIComponent(pathKey)}/${encodeURIComponent(setKey)}/acknowledge`, { method: 'POST' })
}

export function fetchContentVersion(): Promise<{ revision: string; practice_context_revision: string }> {
  return request('/api/content-version')
}
export function markLearningLandmarkSeen(key: string): Promise<{ seen: boolean }> { return request(`/api/learning-landmarks/${encodeURIComponent(key)}/seen`, { method: 'POST' }) }
export function fetchLearningLandmark(key: string): Promise<LearningLandmarkDetail> { return request(`/api/learning-landmarks/${encodeURIComponent(key)}`) }

export function fetchGrammarGuide(guideKey: string): Promise<GrammarGuideDetail> {
  return request<GrammarGuideDetail>(`/api/grammar-guides/${encodeURIComponent(guideKey)}`)
}

export function markGrammarGuideSeen(guideKey: string): Promise<{ seen: boolean }> {
  return request<{ seen: boolean }>(`/api/grammar-guides/${encodeURIComponent(guideKey)}/seen`, { method: 'POST' })
}

export function fetchStats(): Promise<Stats> {
  const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC'
  return request<Stats>(`/api/stats?timezone=${encodeURIComponent(timezone)}`)
}

export async function fetchRecommendations(): Promise<Recommendation[]> {
  const response = await request<{ recommendations: Recommendation[] }>('/api/recommendations')
  return response.recommendations
}

export async function fetchVocabulary(query: string): Promise<VocabularyEntry[]> {
  const response = await request<{ vocabulary: VocabularyEntry[] }>(`/api/vocabulary?query=${encodeURIComponent(query)}`)
  return response.vocabulary
}

export async function fetchFocusWords(): Promise<VocabularyEntry[]> {
  const response = await request<{ vocabulary: VocabularyEntry[] }>('/api/focus-words')
  return response.vocabulary
}

export function fetchContentHealth(category: ContentHealthCategory, offset = 0): Promise<ContentHealthResponse> {
  return request(`/api/content-health?category=${category}&offset=${offset}`)
}

export async function fetchLearningPathReadiness(): Promise<LearningPathReadinessSummary[]> {
  return (await request<{ learning_paths: LearningPathReadinessSummary[] }>('/api/content-health/learning-paths')).learning_paths
}

export function fetchLearningPathReadinessDetail(pathKey: string): Promise<LearningPathReadinessDetail> {
  return request(`/api/content-health/learning-paths/${encodeURIComponent(pathKey)}`)
}

export async function fetchLearningSets(): Promise<LearningSet[]> {
  const response = await request<{ learning_sets: LearningSet[] }>('/api/learning-sets')
  return response.learning_sets
}

export function fetchLearningSet(setKey: string): Promise<LearningSetDetail> {
  return request<LearningSetDetail>(`/api/learning-sets/${encodeURIComponent(setKey)}`)
}

export async function fetchLearningPaths(): Promise<LearningPath[]> {
  const response = await request<{ learning_paths: LearningPath[] }>('/api/learning-paths')
  return response.learning_paths
}

export async function fetchReadingTexts(): Promise<ReadingTextSummary[]> {
  const response = await request<{ reading_texts: ReadingTextSummary[] }>('/api/reading-texts')
  return response.reading_texts
}

export function fetchReadingText(key: string): Promise<ReadingTextDetail> {
  return request(`/api/reading-texts/${encodeURIComponent(key)}`)
}

export function fetchLearningPath(pathKey: string): Promise<LearningPathDetail> {
  return request<LearningPathDetail>(`/api/learning-paths/${encodeURIComponent(pathKey)}`)
}

export function fetchLearningJourney(): Promise<LearningJourneySummary> {
  return request<LearningJourneySummary>('/api/learning-journey')
}

export function setActiveLearningPath(pathKey: string | null): Promise<{ path_key: string | null; set_key: string | null }> {
  return request('/api/learning-paths/active', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ path_key: pathKey }),
  })
}

export function continueActiveLearningPath(): Promise<{ path_key: string | null; set_key: string | null }> {
  return request('/api/learning-paths/active/continue', { method: 'POST' })
}

export function setActiveLearningSet(setKey: string | null): Promise<void> {
  return request('/api/learning-sets/active', {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ set_key: setKey }),
  })
}

export async function addFocusWord(baseWord: string): Promise<void> {
  await request('/api/focus-words', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ base_word: baseWord }),
  })
}

export async function removeFocusWord(baseWord: string): Promise<void> {
  await request(`/api/focus-words/${encodeURIComponent(baseWord)}`, { method: 'DELETE' })
}

export function submitAnswer(questionId: string, selectedOptionId: string, attemptId: string): Promise<AnswerResult> {
  return request<AnswerResult>('/api/answers', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      attempt_id: attemptId,
      question_id: questionId,
      selected_option_id: selectedOptionId,
    }),
  })
}

export function resetMastery(card: CardReference): Promise<{ score: number }> {
  return request<{ score: number }>('/api/cards/reset', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ card }),
  })
}
