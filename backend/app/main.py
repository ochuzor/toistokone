from __future__ import annotations

from contextlib import asynccontextmanager
from contextvars import ContextVar

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse

from .config import Settings, load_settings
from .db import answer_issued_question, card_exists, clear_issued_questions, continue_active_learning_path, get_content_revision, get_practice_context_revision, get_grammar_guide, get_learning_landmark, get_learning_path_detail, get_learning_set_detail, get_stats, initialize_progress_database, issue_questions, list_focus_words, list_learning_paths, list_learning_sets, list_vocabulary, mark_grammar_guide_seen, mark_learning_landmark_seen, remove_focus_word, request_focus_word, reset_card, set_active_learning_path, set_active_learning_set
from .content_health import get_content_health
from .models import ActiveLearningPathRequest, ActiveLearningPathResponse, ActiveLearningSetRequest, ActiveLearningSetResponse, AnswerRequest, AnswerResult, ContentHealthCategory, ContentHealthResponse, ContentVersionResponse, FocusWordRequest, FocusWordResponse, GrammarGuideDetail, GrammarGuideSeenResponse, LearningLandmarkDetail, LearningPathDetail, LearningPathsResponse, LearningSetDetail, LearningSetsResponse, RecommendationsResponse, ResetRequest, ResetResult, SentenceBreakResponse, StatsResponse, VocabularyResponse
from .models import QuizBatchResponse
from .quiz import build_batch, build_sentence_break
from .recommendations import get_recommendations
from .auth import authenticate, create_session, initialize as initialize_accounts, revoke_session, user_for_session
from .models import CurrentUserResponse, LoginRequest

_progress_path: ContextVar[object | None] = ContextVar("progress_path", default=None)


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.settings = load_settings()
    initialize_progress_database(app.state.settings.progress_db_path)
    initialize_accounts(app.state.settings.accounts_db_path or app.state.settings.progress_db_path.with_name("accounts.sqlite"))
    yield


app = FastAPI(title="ToistoKone", lifespan=lifespan)

def current_progress_path():
    selected = _progress_path.get()
    return selected if selected is not None else get_settings().progress_db_path

def _accounts_path():
    settings = get_settings()
    return settings.accounts_db_path or settings.progress_db_path.with_name("accounts.sqlite")

@app.middleware("http")
async def require_authenticated_user(request: Request, call_next):
    if not request.url.path.startswith("/api/") or request.url.path in {"/api/health", "/api/auth/login"}:
        return await call_next(request)
    user = user_for_session(_accounts_path(), request.cookies.get("toistokone_session"))
    if user is None:
        return JSONResponse({"detail": "Sign in is required."}, status_code=401)
    base = get_settings().progress_db_path
    path = base if user.id == 1 else base.with_name(f"{base.stem}-user-{user.id}{base.suffix}")
    initialize_progress_database(path)
    token = _progress_path.set(path)
    request.state.user = user
    try: return await call_next(request)
    finally: _progress_path.reset(token)

@app.post("/api/auth/login", response_model=CurrentUserResponse)
def login(request: LoginRequest, response: Response) -> CurrentUserResponse:
    user = authenticate(_accounts_path(), request.username, request.password)
    if user is None: raise HTTPException(status_code=401, detail="Invalid username or password.")
    response.set_cookie("toistokone_session", create_session(_accounts_path(), user.id), httponly=True, samesite="lax", secure=False, max_age=60 * 60 * 24 * 30)
    return CurrentUserResponse(id=user.id, username=user.username)

@app.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    clear_issued_questions(current_progress_path())
    revoke_session(_accounts_path(), request.cookies.get("toistokone_session"))
    response.delete_cookie("toistokone_session")
    return {"logged_out": True}

@app.get("/api/auth/me", response_model=CurrentUserResponse)
def current_user(request: Request) -> CurrentUserResponse:
    user = request.state.user
    return CurrentUserResponse(id=user.id, username=user.username)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


def get_settings() -> Settings:
    """Expose loaded settings for future route modules."""
    return app.state.settings


@app.get("/api/grammar-guides/{guide_key}", response_model=GrammarGuideDetail)
def grammar_guide(guide_key: str) -> GrammarGuideDetail:
    settings = get_settings()
    guide = get_grammar_guide(settings.content_db_path, current_progress_path(), guide_key)
    if guide is None:
        raise HTTPException(status_code=404, detail="Grammar guide does not exist in current content.")
    return GrammarGuideDetail(**guide)


@app.post("/api/grammar-guides/{guide_key}/seen", response_model=GrammarGuideSeenResponse)
def acknowledge_grammar_guide(guide_key: str) -> GrammarGuideSeenResponse:
    settings = get_settings()
    if not mark_grammar_guide_seen(settings.content_db_path, current_progress_path(), guide_key):
        raise HTTPException(status_code=404, detail="Grammar guide does not exist in current content.")
    return GrammarGuideSeenResponse(seen=True)

@app.get("/api/learning-landmarks/{landmark_key}", response_model=LearningLandmarkDetail)
def learning_landmark(landmark_key: str) -> LearningLandmarkDetail:
    settings = get_settings(); landmark = get_learning_landmark(settings.content_db_path, current_progress_path(), landmark_key)
    if landmark is None: raise HTTPException(status_code=404, detail="Learning landmark does not exist in current content.")
    return LearningLandmarkDetail(**landmark)

@app.post("/api/learning-landmarks/{landmark_key}/seen", response_model=GrammarGuideSeenResponse)
def acknowledge_learning_landmark(landmark_key: str) -> GrammarGuideSeenResponse:
    settings = get_settings()
    if not mark_learning_landmark_seen(settings.content_db_path, current_progress_path(), landmark_key): raise HTTPException(status_code=404, detail="Learning landmark does not exist in current content.")
    return GrammarGuideSeenResponse(seen=True)


def _require_card(request: ResetRequest) -> None:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    if not card_exists(settings.content_db_path, request.card):
        raise HTTPException(status_code=404, detail="Card does not exist in current content.")


@app.post("/api/answers", response_model=AnswerResult)
def answer(request: AnswerRequest) -> AnswerResult:
    try:
        result = answer_issued_question(
            current_progress_path(),
            request.question_id,
            request.selected_option_id,
            request.attempt_id,
            get_settings().card_score_cooldown_minutes,
        )
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return AnswerResult(**result, mastered=result["score_after"] == 3)


@app.post("/api/cards/reset", response_model=ResetResult)
def reset(request: ResetRequest) -> ResetResult:
    _require_card(request)
    return ResetResult(score=reset_card(current_progress_path(), request.card))


@app.get("/api/stats", response_model=StatsResponse)
def stats(timezone: str = Query(default="UTC", min_length=1, max_length=64)) -> StatsResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    try:
        return StatsResponse(**get_stats(settings.content_db_path, current_progress_path(), timezone))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error


@app.get("/api/recommendations", response_model=RecommendationsResponse)
def recommendations() -> RecommendationsResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    return RecommendationsResponse(recommendations=get_recommendations(settings.content_db_path))


@app.get("/api/content-health", response_model=ContentHealthResponse)
def content_health(
    category: ContentHealthCategory = Query(default="missing_profiles"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=50),
) -> ContentHealthResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    health = get_content_health(settings.content_db_path, current_progress_path())
    findings_by_category = {
        "missing_profiles": [finding.__dict__ for finding in health.missing_profiles],
        "base_without_sentences": [finding.__dict__ for finding in health.base_without_sentences],
        "under_supported_forms": [finding.__dict__ for finding in health.under_supported_forms],
        "untracked_sentences": [finding.__dict__ for finding in health.untracked_sentences],
    }
    findings = findings_by_category[category]
    return ContentHealthResponse(
        summary=health.summary(), category=category, offset=offset, total=len(findings), findings=findings[offset:offset + limit]
    )


@app.get("/api/content-version", response_model=ContentVersionResponse)
def content_version() -> ContentVersionResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    return ContentVersionResponse(revision=get_content_revision(settings.content_db_path), practice_context_revision=get_practice_context_revision(settings.content_db_path, current_progress_path()))


@app.get("/api/vocabulary", response_model=VocabularyResponse)
def vocabulary(query: str = Query(default="", max_length=100)) -> VocabularyResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    return VocabularyResponse(vocabulary=list_vocabulary(settings.content_db_path, current_progress_path(), query))


@app.get("/api/learning-sets", response_model=LearningSetsResponse)
def learning_sets() -> LearningSetsResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    return LearningSetsResponse(learning_sets=list_learning_sets(settings.content_db_path, current_progress_path()))


@app.get("/api/learning-sets/{set_key}", response_model=LearningSetDetail)
def learning_set_detail(set_key: str) -> LearningSetDetail:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    try:
        return LearningSetDetail(**get_learning_set_detail(settings.content_db_path, current_progress_path(), set_key))
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.get("/api/learning-paths", response_model=LearningPathsResponse)
def learning_paths() -> LearningPathsResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    return LearningPathsResponse(learning_paths=list_learning_paths(settings.content_db_path, current_progress_path()))


@app.get("/api/learning-paths/{path_key}", response_model=LearningPathDetail)
def learning_path_detail(path_key: str) -> LearningPathDetail:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    try:
        return LearningPathDetail(**get_learning_path_detail(settings.content_db_path, current_progress_path(), path_key))
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.put("/api/learning-paths/active", response_model=ActiveLearningPathResponse)
def active_learning_path(request: ActiveLearningPathRequest) -> ActiveLearningPathResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    try:
        return ActiveLearningPathResponse(**set_active_learning_path(
            settings.content_db_path, current_progress_path(), request.path_key
        ))
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.post("/api/learning-paths/active/continue", response_model=ActiveLearningPathResponse)
def continue_learning_path() -> ActiveLearningPathResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    try:
        return ActiveLearningPathResponse(**continue_active_learning_path(
            settings.content_db_path, current_progress_path()
        ))
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.put("/api/learning-sets/active", response_model=ActiveLearningSetResponse)
def active_learning_set(request: ActiveLearningSetRequest) -> ActiveLearningSetResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    try:
        return ActiveLearningSetResponse(set_key=set_active_learning_set(settings.content_db_path, current_progress_path(), request.set_key))
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.post("/api/focus-words", response_model=FocusWordResponse)
def add_focus_word(request: FocusWordRequest) -> FocusWordResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    try:
        return FocusWordResponse(**request_focus_word(settings.content_db_path, current_progress_path(), request.base_word))
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.get("/api/focus-words", response_model=VocabularyResponse)
def focus_words() -> VocabularyResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    return VocabularyResponse(vocabulary=list_focus_words(settings.content_db_path, current_progress_path()))


@app.delete("/api/focus-words/{base_word}", response_model=FocusWordResponse)
def delete_focus_word(base_word: str) -> FocusWordResponse:
    focused = remove_focus_word(current_progress_path(), base_word)
    if not focused:
        raise HTTPException(status_code=404, detail="Focus request does not exist")
    return FocusWordResponse(**focused)


@app.post("/api/quiz/batch", response_model=QuizBatchResponse)
def quiz_batch() -> QuizBatchResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    return QuizBatchResponse(
        questions=issue_questions(
            current_progress_path(),
            build_batch(settings.content_db_path, current_progress_path(), settings.quiz_batch_size),
        )
    )


@app.post("/api/practice/sentence-break", response_model=SentenceBreakResponse)
def sentence_break() -> SentenceBreakResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    return SentenceBreakResponse(
        sentences=build_sentence_break(settings.content_db_path, current_progress_path())
    )
