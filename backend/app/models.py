from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


CardType = Literal["vocabulary", "word_form"]


class CardReference(BaseModel):
    type: CardType
    base_word: str
    target_form: str = ""


class AnswerRequest(BaseModel):
    attempt_id: str
    question_id: str
    selected_option_id: str


class AnswerResult(BaseModel):
    correct: bool
    score_before: int
    score_after: int
    mastered: bool
    correct_option_id: str


class ResetRequest(BaseModel):
    card: CardReference


class ResetResult(BaseModel):
    score: int


class DailyActivity(BaseModel):
    date: str
    attempts: int
    correct: int
    accuracy_percent: float
    unique_cards: int
    score_increases: int
    newly_mastered: int


class PracticeActivity(BaseModel):
    today: DailyActivity
    days: list[DailyActivity]
    streak_days: int


class StatsResponse(BaseModel):
    activity: PracticeActivity


class RecommendationExample(BaseModel):
    finnish: str
    english_translations: list[str]


class Recommendation(BaseModel):
    word: str
    frequency_rank: int
    frequency_count: int
    related_vocabulary_count: int
    observed_forms: list[str]
    chain_words: list[str]
    examples: list[RecommendationExample]


class RecommendationsResponse(BaseModel):
    recommendations: list[Recommendation]


class VocabularyEntry(BaseModel):
    finnish: str
    meanings: list[str]
    score: int
    last_practiced_at: str | None
    focus_requested_at: str | None


class VocabularyResponse(BaseModel):
    vocabulary: list[VocabularyEntry]


class FocusWordRequest(BaseModel):
    base_word: str


class FocusWordResponse(BaseModel):
    base_word: str
    requested_at: str


class LearningSetCardStats(BaseModel):
    total: int
    mastered: int


class LearningSet(BaseModel):
    key: str
    title: str
    words: LearningSetCardStats
    word_forms: LearningSetCardStats
    active: bool


class LearningSetsResponse(BaseModel):
    learning_sets: list[LearningSet]


class LearningSetWord(BaseModel):
    finnish: str
    meanings: list[str]
    score: int
    word_forms: LearningSetCardStats


class LearningSetDetail(BaseModel):
    key: str
    title: str
    active: bool
    words: list[LearningSetWord]


class LearningPathProgress(BaseModel):
    total: int
    qualified: int
    percent: float | None
    introduced_total: int = 0
    introduced_qualified: int = 0
    introduced_percent: float | None = None


class LearningPathBaseProgress(BaseModel):
    total: int
    qualified: int
    percent: float | None


class LearningPathStep(BaseModel):
    ordinal: int
    key: str
    title: str
    state: Literal["completed", "available", "locked"]
    vocabulary: LearningPathBaseProgress
    word_forms: LearningPathProgress


class JourneyFamily(BaseModel):
    key: str
    label: str
    state: Literal["available", "waiting_for_wave", "waiting_for_compatible_words"]
    compatible_words: int


class LearningPathSuccessor(BaseModel):
    key: str
    title: str
    completed: bool


class LearningPathCompletionSummary(BaseModel):
    base_words: LearningPathBaseProgress
    word_forms: LearningPathProgress
    available_families: list[JourneyFamily]
    successor: LearningPathSuccessor | None = None


class LearningPath(BaseModel):
    key: str
    title: str
    sets: LearningSetCardStats
    word_forms: LearningPathProgress
    completed: bool
    next_step: LearningPathStep | None = None
    active: bool = False
    active_set_key: str | None = None
    completion_summary: LearningPathCompletionSummary | None = None


class LearningPathsResponse(BaseModel):
    learning_paths: list[LearningPath]


class LearningPathDetail(BaseModel):
    key: str
    title: str
    steps: list[LearningPathStep]
    completed: bool
    word_forms: LearningPathProgress
    active: bool = False
    active_set_key: str | None = None
    completion_summary: LearningPathCompletionSummary | None = None


class LearningJourneySummary(BaseModel):
    mode: Literal["learning_path", "learning_set", "free_practice"]
    mode_label: str
    scope_label: str
    active_path_key: str | None = None
    active_set_key: str | None = None
    base_words: LearningPathProgress
    available_families: list[JourneyFamily]
    next_threshold: int | None = None
    remaining_score_two_words: int | None = None
    families: list[JourneyFamily]
    grammar_focus: dict[str, object] | None = None


class JourneyCardExplanation(BaseModel):
    mode_label: str
    scope_label: str
    role: Literal["new", "review", "reinforcement", "focus"]
    reason: str


class ActiveLearningPathRequest(BaseModel):
    path_key: str | None = None


class ActiveLearningPathResponse(BaseModel):
    path_key: str | None = None
    set_key: str | None = None


class ActiveLearningSetRequest(BaseModel):
    set_key: str | None = None


class ActiveLearningSetResponse(BaseModel):
    set_key: str | None = None


class ContentVersionResponse(BaseModel):
    revision: str
    practice_context_revision: str


class LoginRequest(BaseModel):
    username: str
    password: str


class CurrentUserResponse(BaseModel):
    id: int
    username: str
    is_admin: bool
    must_change_password: bool


class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str


class AdminUser(BaseModel):
    id: int
    username: str
    is_admin: bool
    is_active: bool
    must_change_password: bool


class AdminUsersResponse(BaseModel):
    users: list[AdminUser]


class CreateAdminUserRequest(BaseModel):
    username: str


class TemporaryPasswordResponse(AdminUser):
    temporary_password: str


class QuizOption(BaseModel):
    id: str
    text: str


class GrammarGuideExample(BaseModel):
    finnish: str
    english: str


class GrammarGuideSummary(BaseModel):
    key: str
    kind: Literal["form", "awareness"]
    title: str
    summary: str
    examples: list[GrammarGuideExample]
    seen: bool
    sentence_specific: bool = False


class GrammarGuideDetail(GrammarGuideSummary):
    target_forms: list[str]
    details_markdown: str


class GrammarGuideSeenResponse(BaseModel):
    seen: bool


class SentenceNoteSummary(BaseModel):
    key: str
    guide_key: str
    title: str
    summary: str
    details_markdown: str


class LearningLandmarkSummary(BaseModel):
    key: str
    target_type: Literal["path", "set"]
    target_key: str
    title: str
    summary: str
    examples: list[GrammarGuideExample]
    seen: bool


class LearningLandmarkDetail(LearningLandmarkSummary):
    details_markdown: str


class GuidanceReference(BaseModel):
    source: Literal["guide", "note", "landmark"]
    key: str


class GuidanceBundle(BaseModel):
    automatic: list[GuidanceReference] = Field(default_factory=list)
    on_demand: list[GuidanceReference] = Field(default_factory=list)
    landmark_reminders: list[GuidanceReference] = Field(default_factory=list)


class QuizQuestion(BaseModel):
    question_id: str
    expires_at: str
    card: CardReference
    score: int
    prompt: str
    hint: str | None = None
    english_translations: list[str]
    options: list[QuizOption]
    grammar_guides: list[GrammarGuideSummary] = Field(default_factory=list)
    sentence_notes: list[SentenceNoteSummary] = Field(default_factory=list)
    learning_landmarks: list[LearningLandmarkSummary] = Field(default_factory=list)
    guidance: GuidanceBundle = Field(default_factory=GuidanceBundle)
    journey_explanation: JourneyCardExplanation
    word_graph_source: str | None = None


class WordGraphChild(BaseModel):
    finnish: str
    meanings: list[str] = Field(default_factory=list)
    navigable: bool


class WordGraphNode(BaseModel):
    finnish: str
    children: list[WordGraphChild]


class QuizBatchResponse(BaseModel):
    questions: list[QuizQuestion]


class PracticeSentence(BaseModel):
    finnish: str
    graph_segments: list["SentenceGraphSegment"] = Field(default_factory=list)
    english_translations: list[str]
    grammar_guides: list[GrammarGuideSummary] = Field(default_factory=list)
    sentence_notes: list[SentenceNoteSummary] = Field(default_factory=list)
    guidance: GuidanceBundle = Field(default_factory=GuidanceBundle)


class SentenceGraphSegment(BaseModel):
    text: str
    word_graph_source: str | None = None


class ReadingTextParagraph(BaseModel):
    heading: str | None = None
    finnish: str


class SentenceBreakResponse(BaseModel):
    kind: Literal["sentences"] = "sentences"
    sentences: list[PracticeSentence] = Field(default_factory=list)
    guidance: GuidanceBundle = Field(default_factory=GuidanceBundle)


class ReadingTextProgress(BaseModel):
    total: int
    qualified: int
    percent: float


class ReadingTextSummary(BaseModel):
    key: str
    title: str
    path_key: str
    difficulty: int
    unlocked: bool
    progress: ReadingTextProgress


class ReadingTextsResponse(BaseModel):
    reading_texts: list[ReadingTextSummary]


class ReadingTextDetail(ReadingTextSummary):
    paragraphs: list[ReadingTextParagraph]


class PathSetCompletionNotice(BaseModel):
    path_key: str
    set_key: str
    set_title: str
    next_set_key: str | None = None
    next_set_title: str | None = None


class PathSetCompletionNoticeResponse(BaseModel):
    notice: PathSetCompletionNotice | None = None


class PathSetCompletionAcknowledgement(BaseModel):
    acknowledged: bool


ContentHealthCategory = Literal["missing_profiles", "base_without_sentences", "under_supported_forms", "untracked_sentences"]


class ContentHealthSummary(BaseModel):
    missing_profiles: int
    base_without_sentences: int
    under_supported_forms: int
    untracked_sentences: int


class ContentHealthFinding(BaseModel):
    word: str | None = None
    base_word: str | None = None
    form: str | None = None
    prompt_label: str | None = None
    sentence_count: int | None = None
    finnish: str | None = None
    english_translations: list[str] | None = None
    priority_reason: str | None = None


class ContentHealthResponse(BaseModel):
    summary: ContentHealthSummary
    category: ContentHealthCategory
    offset: int
    total: int
    findings: list[ContentHealthFinding]


class LearningPathReadinessSummary(BaseModel):
    key: str
    title: str
    reachable_families: list[str]
    warning_count: int


class LearningPathReadinessDetail(LearningPathReadinessSummary):
    missing_profiles: list[str]
    base_without_sentences: list[str]
    blocked_families: list[tuple[str, int]]
    under_supported_forms: list[ContentHealthFinding]


class LearningPathReadinessResponse(BaseModel):
    learning_paths: list[LearningPathReadinessSummary]
