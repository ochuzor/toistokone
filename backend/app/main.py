from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import JSONResponse
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from .config import Settings, load_settings
from .db import acknowledge_active_path_set_completion, answer_issued_question, card_exists, clear_issued_questions, continue_active_learning_path, get_active_path_set_completion_notice, get_content_revision, get_learning_journey_summary, get_practice_context_revision, get_grammar_guide, get_learning_landmark, get_learning_path_detail, get_learning_set_detail, get_stats, get_word_connection_interlude, initialize_progress_database, issue_questions, list_focus_words, list_learning_paths, list_learning_sets, list_vocabulary, mark_grammar_guide_seen, mark_learning_landmark_seen, mark_passage_read, mark_word_connection_prompted, record_form_introduction_batch, record_path_base_introduction_batch, remove_focus_word, request_focus_word, reset_card, set_active_learning_path, set_active_learning_set, set_current_user_id
from .content_health import get_learning_path_readiness, get_stored_content_health_category
from .models import ActiveLearningPathRequest, ActiveLearningPathResponse, ActiveLearningSetRequest, ActiveLearningSetResponse, AdminUser, AdminUsersResponse, AnswerRequest, AnswerResult, ChangePasswordRequest, ContentHealthCategory, ContentHealthResponse, ContentVersionResponse, CreateAdminUserRequest, FocusWordRequest, FocusWordResponse, GrammarGuideDetail, GrammarGuideSeenResponse, LearningJourneySummary, LearningLandmarkDetail, LearningPathDetail, LearningPathReadinessDetail, LearningPathReadinessResponse, LearningPathsResponse, LearningSetDetail, LearningSetsResponse, PassageReadResponse, PathSetCompletionAcknowledgement, PathSetCompletionNoticeResponse, RecommendationsResponse, ResetRequest, ResetResult, SentenceBreakResponse, StatsResponse, TemporaryPasswordResponse, VocabularyResponse, WordConnectionInterludeResponse, WordConnectionPromptedResponse
from .models import QuizBatchResponse
from .guidance import reading_break_guidance
from .quiz import build_batch_plan, build_passage_break, build_sentence_break
from .recommendations import get_recommendations
from .auth import authenticate, change_password, configure_admin, create_session, create_temporary_user, deactivate_user, initialize as initialize_accounts, list_users, reset_temporary_password, revoke_session, user_for_session
from .models import CurrentUserResponse, LoginRequest

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.settings = load_settings()
    initialize_progress_database(app.state.settings.user_db_path)
    initialize_accounts(app.state.settings.user_db_path)
    try:
        configure_admin(
            app.state.settings.user_db_path,
            app.state.settings.admin_username,
        )
    except ValueError as error:
        raise RuntimeError(str(error)) from error
    yield


_initial_settings = load_settings()
app = FastAPI(title="ToistoKone", lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(_initial_settings.allowed_hosts))

def current_progress_path():
    return get_settings().user_db_path

def _accounts_path():
    return get_settings().user_db_path


def _user_response(user) -> CurrentUserResponse:
    return CurrentUserResponse(
        id=user.id,
        username=user.username,
        is_admin=user.is_admin,
        must_change_password=user.must_change_password,
    )


def _admin_user(user) -> AdminUser:
    return AdminUser(
        id=user.id,
        username=user.username,
        is_admin=user.is_admin,
        is_active=user.is_active,
        must_change_password=user.must_change_password,
    )


def _require_admin(request: Request):
    user = request.state.user
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Administrator access is required.")
    return user

@app.middleware("http")
async def require_authenticated_user(request: Request, call_next):
    if not request.url.path.startswith("/api/") or request.url.path in {"/api/health", "/api/auth/login"}:
        return await call_next(request)
    user = user_for_session(_accounts_path(), request.cookies.get("toistokone_session"))
    if user is None:
        return JSONResponse({"detail": "Sign in is required."}, status_code=401)
    token = set_current_user_id(user.id)
    request.state.user = user
    if user.must_change_password and request.url.path not in {"/api/auth/me", "/api/auth/change-password", "/api/auth/logout"}:
        set_current_user_id(None, token)
        return JSONResponse({"detail": "Change your temporary password before continuing."}, status_code=403)
    try: return await call_next(request)
    finally: set_current_user_id(None, token)

@app.post("/api/auth/login", response_model=CurrentUserResponse)
def login(request: LoginRequest, response: Response) -> CurrentUserResponse:
    user = authenticate(_accounts_path(), request.username, request.password)
    if user is None: raise HTTPException(status_code=401, detail="Invalid username or password.")
    response.set_cookie("toistokone_session", create_session(_accounts_path(), user.id), httponly=True, samesite="lax", secure=get_settings().cookie_secure, max_age=60 * 60 * 24 * 30)
    return _user_response(user)

@app.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict[str, bool]:
    clear_issued_questions(current_progress_path())
    revoke_session(_accounts_path(), request.cookies.get("toistokone_session"))
    response.delete_cookie("toistokone_session")
    return {"logged_out": True}

@app.get("/api/auth/me", response_model=CurrentUserResponse)
def current_user(request: Request) -> CurrentUserResponse:
    return _user_response(request.state.user)


@app.post("/api/auth/change-password", response_model=CurrentUserResponse)
def update_password(request: Request, payload: ChangePasswordRequest) -> CurrentUserResponse:
    user = request.state.user
    try:
        change_password(_accounts_path(), user.id, payload.current_password, payload.new_password)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    refreshed = user_for_session(_accounts_path(), request.cookies.get("toistokone_session"))
    if refreshed is None:
        raise HTTPException(status_code=401, detail="Sign in is required.")
    return _user_response(refreshed)


@app.get("/api/admin/users", response_model=AdminUsersResponse)
def admin_users(request: Request) -> AdminUsersResponse:
    _require_admin(request)
    return AdminUsersResponse(users=[_admin_user(user) for user in list_users(_accounts_path())])


@app.post("/api/admin/users", response_model=TemporaryPasswordResponse, status_code=201)
def create_admin_user(request: Request, payload: CreateAdminUserRequest) -> TemporaryPasswordResponse:
    _require_admin(request)
    try:
        user, password = create_temporary_user(_accounts_path(), payload.username)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error
    return TemporaryPasswordResponse(**_admin_user(user).model_dump(), temporary_password=password)


@app.post("/api/admin/users/{user_id}/reset-password", response_model=TemporaryPasswordResponse)
def reset_admin_user_password(user_id: int, request: Request) -> TemporaryPasswordResponse:
    _require_admin(request)
    try:
        password = reset_temporary_password(_accounts_path(), user_id)
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    user = next((candidate for candidate in list_users(_accounts_path()) if candidate.id == user_id), None)
    if user is None:
        raise HTTPException(status_code=404, detail="User does not exist.")
    return TemporaryPasswordResponse(**_admin_user(user).model_dump(), temporary_password=password)


@app.post("/api/admin/users/{user_id}/deactivate", response_model=AdminUser)
def deactivate_admin_user(user_id: int, request: Request) -> AdminUser:
    admin = _require_admin(request)
    if user_id == admin.id:
        raise HTTPException(status_code=409, detail="You cannot deactivate your own administrator account.")
    if not deactivate_user(_accounts_path(), user_id):
        raise HTTPException(status_code=404, detail="Active user does not exist.")
    user = next(candidate for candidate in list_users(_accounts_path()) if candidate.id == user_id)
    return _admin_user(user)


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
def recommendations(request: Request) -> RecommendationsResponse:
    _require_admin(request)
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    return RecommendationsResponse(recommendations=get_recommendations(settings.content_db_path))


@app.get("/api/content-health", response_model=ContentHealthResponse)
def content_health(
    request: Request,
    category: ContentHealthCategory = Query(default="missing_profiles"),
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=50),
) -> ContentHealthResponse:
    _require_admin(request)
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    try:
        summary, findings = get_stored_content_health_category(
            settings.content_db_path, category, current_progress_path(), request.state.user.id,
        )
    except LookupError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return ContentHealthResponse(
        summary=summary, category=category, offset=offset, total=len(findings),
        findings=[finding.__dict__ for finding in findings[offset:offset + limit]],
    )


@app.get("/api/content-health/learning-paths", response_model=LearningPathReadinessResponse)
def learning_path_readiness(request: Request) -> LearningPathReadinessResponse:
    _require_admin(request)
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    try:
        readiness = get_learning_path_readiness(settings.content_db_path)
    except LookupError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return LearningPathReadinessResponse(learning_paths=[{
        "key": item.key, "title": item.title, "reachable_families": item.reachable_families,
        "warning_count": item.warning_count,
    } for item in readiness])


@app.get("/api/content-health/learning-paths/{path_key}", response_model=LearningPathReadinessDetail)
def learning_path_readiness_detail(path_key: str, request: Request) -> LearningPathReadinessDetail:
    _require_admin(request)
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    try:
        item = next((candidate for candidate in get_learning_path_readiness(settings.content_db_path) if candidate.key == path_key), None)
    except LookupError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if item is None:
        raise HTTPException(status_code=404, detail="Learning path does not exist in current content.")
    return LearningPathReadinessDetail(
        key=item.key, title=item.title, reachable_families=item.reachable_families, warning_count=item.warning_count,
        missing_profiles=item.missing_profiles, base_without_sentences=item.base_without_sentences,
        blocked_families=item.blocked_families,
        under_supported_forms=[finding.__dict__ for finding in item.under_supported_forms],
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


@app.get("/api/learning-journey", response_model=LearningJourneySummary)
def learning_journey() -> LearningJourneySummary:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    return LearningJourneySummary(**get_learning_journey_summary(settings.content_db_path, current_progress_path()))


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
    batch = build_batch_plan(settings.content_db_path, current_progress_path(), settings.quiz_batch_size)
    questions = issue_questions(current_progress_path(), batch.questions)
    if questions:
        record_form_introduction_batch(
            current_progress_path(), set(batch.eligible_new_form_keys), set(batch.introduced_new_form_keys)
        )
        if batch.active_path_base_cadence is not None:
            record_path_base_introduction_batch(current_progress_path(), *batch.active_path_base_cadence)
    return QuizBatchResponse(questions=questions)


@app.post("/api/practice/sentence-break", response_model=SentenceBreakResponse)
def sentence_break(prefer_passage: bool = False) -> SentenceBreakResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    if prefer_passage:
        passage = build_passage_break(settings.content_db_path, current_progress_path())
        if passage is not None:
            return SentenceBreakResponse(kind="passage", passage=passage)
    sentences = build_sentence_break(settings.content_db_path, current_progress_path())
    return SentenceBreakResponse(kind="sentences", sentences=sentences, guidance=reading_break_guidance(sentences))


@app.post("/api/practice/passages/{passage_key}/read", response_model=PassageReadResponse)
def passage_read(passage_key: str) -> PassageReadResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    if not mark_passage_read(settings.content_db_path, current_progress_path(), passage_key):
        raise HTTPException(status_code=404, detail="Passage does not exist")
    return PassageReadResponse(read=True)


@app.post("/api/practice/word-connections/next", response_model=WordConnectionInterludeResponse)
def word_connection_interlude() -> WordConnectionInterludeResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    return WordConnectionInterludeResponse(connection=get_word_connection_interlude(
        settings.content_db_path, current_progress_path()
    ))


@app.post("/api/practice/word-connections/{connection_key}/prompted", response_model=WordConnectionPromptedResponse)
def word_connection_prompted(connection_key: str) -> WordConnectionPromptedResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    if not mark_word_connection_prompted(settings.content_db_path, current_progress_path(), connection_key):
        raise HTTPException(status_code=404, detail="Word connection does not exist in current content.")
    return WordConnectionPromptedResponse(prompted=True)


@app.post("/api/practice/path-set-completion", response_model=PathSetCompletionNoticeResponse)
def active_path_set_completion() -> PathSetCompletionNoticeResponse:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    return PathSetCompletionNoticeResponse(notice=get_active_path_set_completion_notice(
        settings.content_db_path, current_progress_path()
    ))


@app.post("/api/practice/path-set-completion/{path_key}/{set_key}/acknowledge", response_model=PathSetCompletionAcknowledgement)
def acknowledge_path_set_completion(path_key: str, set_key: str) -> PathSetCompletionAcknowledgement:
    settings = get_settings()
    if not settings.content_db_path.exists():
        raise HTTPException(status_code=503, detail="Content database is missing; run the import pipeline.")
    if not acknowledge_active_path_set_completion(settings.content_db_path, current_progress_path(), path_key, set_key):
        raise HTTPException(status_code=409, detail="Learning-set completion notice is no longer available.")
    return PathSetCompletionAcknowledgement(acknowledged=True)
