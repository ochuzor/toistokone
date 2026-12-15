from __future__ import annotations

import json
import math
import sqlite3
import hashlib
from contextvars import ContextVar, Token
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .models import CardReference
from .journey import DEFAULT_GRAMMAR_THRESHOLDS, JourneyFrontier, calculate_frontier, grammar_family_label, grammar_waves
from ..sqlite import open_connection


PROGRESS_SCHEMA = """
CREATE TABLE IF NOT EXISTS card_progress (
  user_id INTEGER NOT NULL DEFAULT 1,
  card_type TEXT NOT NULL CHECK (card_type IN ('vocabulary', 'word_form')),
  base_word TEXT NOT NULL,
  target_form TEXT NOT NULL DEFAULT '',
  score INTEGER NOT NULL DEFAULT 0 CHECK (score BETWEEN 0 AND 3),
  last_practiced_at TEXT,
  last_score_increased_at TEXT,
  attempt_count INTEGER NOT NULL DEFAULT 0,
  correct_count INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (user_id, card_type, base_word, target_form)
);
CREATE INDEX IF NOT EXISTS idx_card_progress_user_score_time ON card_progress(user_id, score, last_practiced_at);
CREATE TABLE IF NOT EXISTS practice_attempts (
  id INTEGER PRIMARY KEY,
  user_id INTEGER NOT NULL DEFAULT 1,
  attempt_id TEXT NOT NULL UNIQUE,
  card_type TEXT NOT NULL,
  base_word TEXT NOT NULL,
  target_form TEXT NOT NULL DEFAULT '',
  correct INTEGER NOT NULL CHECK (correct IN (0, 1)),
  score_before INTEGER NOT NULL,
  score_after INTEGER NOT NULL,
  answered_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_attempts_user_card ON practice_attempts(user_id, card_type, base_word, target_form, answered_at);
CREATE INDEX IF NOT EXISTS idx_attempts_user_answered_at ON practice_attempts(user_id, answered_at);
CREATE TABLE IF NOT EXISTS focus_vocabulary (
  user_id INTEGER NOT NULL DEFAULT 1,
  base_word TEXT NOT NULL,
  requested_at TEXT NOT NULL
  , PRIMARY KEY (user_id, base_word)
);
CREATE INDEX IF NOT EXISTS idx_focus_vocabulary_user_requested ON focus_vocabulary(user_id, requested_at);
CREATE TABLE IF NOT EXISTS active_learning_set (
  user_id INTEGER NOT NULL DEFAULT 1,
  singleton INTEGER NOT NULL DEFAULT 1 CHECK (singleton = 1),
  set_key TEXT NOT NULL
  , PRIMARY KEY (user_id, singleton)
);
CREATE TABLE IF NOT EXISTS active_learning_path (
  user_id INTEGER NOT NULL DEFAULT 1,
  singleton INTEGER NOT NULL DEFAULT 1 CHECK (singleton = 1),
  path_key TEXT NOT NULL,
  set_key TEXT,
  PRIMARY KEY (user_id, singleton)
);
CREATE TABLE IF NOT EXISTS grammar_guide_progress (
  user_id INTEGER NOT NULL DEFAULT 1,
  guide_key TEXT NOT NULL,
  seen_at TEXT NOT NULL
  , PRIMARY KEY (user_id, guide_key)
);
CREATE TABLE IF NOT EXISTS learning_landmark_progress (
  user_id INTEGER NOT NULL DEFAULT 1,
  landmark_key TEXT NOT NULL,
  seen_at TEXT NOT NULL
  , PRIMARY KEY (user_id, landmark_key)
);
CREATE TABLE IF NOT EXISTS issued_questions (
  question_id TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL DEFAULT 1,
  card_json TEXT NOT NULL,
  options_json TEXT NOT NULL,
  correct_option_id TEXT NOT NULL,
  issued_at TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  answered_at TEXT,
  answered_attempt_id TEXT,
  answered_selected_option_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_issued_questions_user_expiry ON issued_questions(user_id, expires_at);
CREATE TABLE IF NOT EXISTS form_introduction_progress (
  user_id INTEGER NOT NULL DEFAULT 1,
  base_word TEXT NOT NULL,
  target_form TEXT NOT NULL,
  available_batch_count INTEGER NOT NULL DEFAULT 0,
  available_since TEXT NOT NULL,
  introduced_at TEXT,
  PRIMARY KEY (user_id, base_word, target_form)
);
CREATE INDEX IF NOT EXISTS idx_form_introduction_progress_user_waiting
  ON form_introduction_progress(user_id, introduced_at, available_batch_count, available_since);
CREATE TABLE IF NOT EXISTS path_set_completion_notice_progress (
  user_id INTEGER NOT NULL DEFAULT 1,
  path_key TEXT NOT NULL,
  set_key TEXT NOT NULL,
  acknowledged_at TEXT NOT NULL,
  PRIMARY KEY (user_id, path_key, set_key)
);
CREATE TABLE IF NOT EXISTS path_base_introduction_progress (
  user_id INTEGER NOT NULL DEFAULT 1,
  path_key TEXT NOT NULL,
  set_key TEXT NOT NULL,
  issued_batch_count INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (user_id, path_key, set_key)
);
CREATE TABLE IF NOT EXISTS path_grammar_focus_progress (
  user_id INTEGER NOT NULL DEFAULT 1,
  path_key TEXT NOT NULL,
  family_key TEXT NOT NULL,
  started_at TEXT NOT NULL,
  target_card_count INTEGER NOT NULL,
  required_form_keys_json TEXT NOT NULL,
  PRIMARY KEY (user_id, path_key)
);
CREATE TABLE IF NOT EXISTS reading_text_unlock_progress (
  user_id INTEGER NOT NULL DEFAULT 1,
  reading_text_key TEXT NOT NULL,
  unlocked_at TEXT NOT NULL,
  PRIMARY KEY (user_id, reading_text_key)
);
"""


def initialize_progress_database(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open_connection(path) as connection:
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=5000")
        for table in (
            "card_progress", "practice_attempts", "focus_vocabulary", "active_learning_set",
            "active_learning_path", "grammar_guide_progress", "learning_landmark_progress", "issued_questions",
            "form_introduction_progress",
        ):
            columns = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
            if columns and "user_id" not in columns:
                connection.execute(f"ALTER TABLE {table} ADD COLUMN user_id INTEGER NOT NULL DEFAULT 1")
        connection.executescript(PROGRESS_SCHEMA)
        columns = {row[1] for row in connection.execute("PRAGMA table_info(card_progress)")}
        if "last_score_increased_at" not in columns:
            connection.execute("ALTER TABLE card_progress ADD COLUMN last_score_increased_at TEXT")
        issued_columns = {row[1] for row in connection.execute("PRAGMA table_info(issued_questions)")}
        if issued_columns and "answered_attempt_id" not in issued_columns:
            connection.execute("ALTER TABLE issued_questions ADD COLUMN answered_attempt_id TEXT")
        if issued_columns and "answered_selected_option_id" not in issued_columns:
            connection.execute("ALTER TABLE issued_questions ADD COLUMN answered_selected_option_id TEXT")


_USER_SCOPED_TABLES = (
    "card_progress", "practice_attempts", "focus_vocabulary", "active_learning_set", "active_learning_path",
    "grammar_guide_progress", "learning_landmark_progress", "issued_questions",
    "form_introduction_progress", "path_set_completion_notice_progress",
    "path_base_introduction_progress",
    "path_grammar_focus_progress",
    "reading_text_unlock_progress",
)
_current_user_id: ContextVar[int | None] = ContextVar("current_user_id", default=None)


def set_current_user_id(user_id: int | None, token: Token[int | None] | None = None) -> Token[int | None] | None:
    """Set/reset request-local user scope; direct callers retain user 1 for tests."""
    if token is not None:
        _current_user_id.reset(token)
        return None
    return _current_user_id.set(user_id)


def current_user_id() -> int:
    return _current_user_id.get() or 1


def attach_user_progress(connection: sqlite3.Connection, path: Path, user_id: int | None = None) -> None:
    """Attach the unified user database with request-local, user-filtered views."""
    user_id = user_id or current_user_id()
    connection.execute("ATTACH DATABASE ? AS progress", (str(path),))
    for table in _USER_SCOPED_TABLES:
        connection.execute(
            f"CREATE TEMP VIEW user_{table} AS SELECT * FROM progress.{table} WHERE user_id = {int(user_id)}"
        )


def get_content_revision(path: Path) -> str:
    """Return the pipeline revision, with a stable fallback for legacy content."""
    fallback = f"legacy-{path.stat().st_mtime_ns}-{path.stat().st_size}"
    try:
        with open_connection(path) as connection:
            row = connection.execute(
                "SELECT value FROM content_metadata WHERE key = 'revision'"
            ).fetchone()
    except sqlite3.OperationalError:
        return fallback
    return row[0] if row else fallback


@dataclass(frozen=True)
class JourneyScope:
    released_words: frozenset[str]
    meaning_quizzable_words: frozenset[str]
    score_two_words: frozenset[str]
    mastered_base_words: frozenset[str]
    form_keys_by_word: dict[str, set[str]]
    form_scores: dict[tuple[str, str], int]


@dataclass(frozen=True)
class JourneyEligibility:
    released_words: frozenset[str]
    mastered_base_words: frozenset[str]
    frontier: JourneyFrontier


@dataclass(frozen=True)
class ActivePathJourney(JourneyEligibility):
    path_key: str
    active_set_key: str


@dataclass(frozen=True)
class ActiveSetJourney(JourneyEligibility):
    set_key: str


def _scope_from_rows(rows: list[tuple[object, ...]]) -> JourneyScope:
    released_words: set[str] = set()
    meaning_quizzable_words: set[str] = set()
    score_two_words: set[str] = set()
    mastered_base_words: set[str] = set()
    form_keys_by_word: dict[str, set[str]] = {}
    form_scores: dict[tuple[str, str], int] = {}
    for word, meaning_quizzable, vocabulary_score, card_key, form_score in rows:
        released_words.add(word)
        if meaning_quizzable:
            meaning_quizzable_words.add(word)
        if not meaning_quizzable or vocabulary_score >= 2:
            score_two_words.add(word)
        if not meaning_quizzable or vocabulary_score == 3:
            mastered_base_words.add(word)
        if card_key is not None:
            form_keys_by_word.setdefault(word, set()).add(card_key)
            form_scores[(word, card_key)] = form_score
    return JourneyScope(
        frozenset(released_words), frozenset(meaning_quizzable_words), frozenset(score_two_words),
        frozenset(mastered_base_words), form_keys_by_word, form_scores,
    )


def _journey_scope(connection: sqlite3.Connection, set_keys: tuple[str, ...] | None = None) -> JourneyScope:
    source = "vocabulary"
    where = ""
    parameters: tuple[str, ...] = ()
    if set_keys is not None:
        placeholders = ", ".join("?" for _ in set_keys)
        source = "learning_set_words JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id"
        where = f"WHERE learning_set_words.set_key IN ({placeholders})"
        parameters = set_keys
    rows = connection.execute(
        f"""SELECT vocabulary.finnish, vocabulary.meaning_quizzable,
                    COALESCE(vocabulary_progress.score, 0), word_forms.card_key,
                    COALESCE(form_progress.score, 0)
             FROM {source}
             LEFT JOIN word_forms ON word_forms.vocabulary_id = vocabulary.id
             LEFT JOIN user_card_progress AS vocabulary_progress
               ON vocabulary_progress.card_type = 'vocabulary'
              AND vocabulary_progress.base_word = vocabulary.finnish
              AND vocabulary_progress.target_form = ''
             LEFT JOIN user_card_progress AS form_progress
               ON form_progress.card_type = 'word_form'
              AND form_progress.base_word = vocabulary.finnish
              AND form_progress.target_form = word_forms.card_key
             {where}""",
        parameters,
    ).fetchall()
    return _scope_from_rows(rows)


def _frontier(scope: JourneyScope, thresholds: tuple[int, ...]) -> JourneyEligibility:
    frontier = calculate_frontier(thresholds, scope.released_words, scope.score_two_words, scope.form_keys_by_word)
    return JourneyEligibility(scope.released_words, scope.mastered_base_words, frontier)


def get_active_path_journey(content_path: Path, progress_path: Path, user_id: int | None = None) -> ActivePathJourney | None:
    """Return the active path's released vocabulary and grammar frontier."""
    try:
        with open_connection(content_path) as connection:
            attach_user_progress(connection, progress_path, user_id)
            active_path = connection.execute(
                "SELECT path_key, set_key FROM user_active_learning_path WHERE singleton = 1"
            ).fetchone()
            if active_path is None or active_path[1] is None:
                return None
            path_key, active_set_key = active_path
            path = connection.execute(
                "SELECT grammar_thresholds_json FROM learning_paths WHERE key = ?", (path_key,)
            ).fetchone()
            if path is None:
                return None
            path_sets = connection.execute(
                "SELECT set_key FROM learning_path_sets WHERE path_key = ? ORDER BY ordinal", (path_key,)
            ).fetchall()
            set_keys = tuple(set_key for (set_key,) in path_sets)
            if active_set_key not in set_keys:
                return None
            released_set_keys = set_keys[:set_keys.index(active_set_key) + 1]
            scope = _journey_scope(connection, released_set_keys)
            eligibility = _frontier(scope, tuple(json.loads(path[0])))
            return ActivePathJourney(
                eligibility.released_words,
                eligibility.mastered_base_words,
                eligibility.frontier,
                path_key,
                active_set_key,
            )
    except sqlite3.OperationalError:
        # Content imported before learning paths remains usable.
        return None


def get_active_set_journey(content_path: Path, progress_path: Path, user_id: int | None = None) -> ActiveSetJourney | None:
    """Return the capped core frontier for a standalone selected learning set."""
    try:
        with open_connection(content_path) as connection:
            attach_user_progress(connection, progress_path, user_id)
            if connection.execute("SELECT 1 FROM user_active_learning_path WHERE singleton = 1").fetchone():
                return None
            active_set = connection.execute(
                "SELECT set_key FROM user_active_learning_set WHERE singleton = 1"
            ).fetchone()
            if active_set is None:
                return None
            scope = _journey_scope(connection, (active_set[0],))
            qualified_base_words = len(scope.meaning_quizzable_words.intersection(scope.score_two_words))
            base_total = len(scope.meaning_quizzable_words)
            if base_total and qualified_base_words / base_total < 0.7:
                frontier = JourneyFrontier(0, frozenset(), frozenset())
            else:
                frontier = calculate_frontier((1,), scope.released_words, scope.score_two_words, scope.form_keys_by_word)
            return ActiveSetJourney(scope.released_words, scope.mastered_base_words, frontier, active_set[0])
    except sqlite3.OperationalError:
        return None


def get_free_practice_journey(content_path: Path, progress_path: Path, user_id: int | None = None) -> JourneyEligibility:
    """Return the global free-practice grammar frontier."""
    with open_connection(content_path) as connection:
        attach_user_progress(connection, progress_path, user_id)
        return _frontier(_journey_scope(connection), DEFAULT_GRAMMAR_THRESHOLDS)


def _journey_family_summaries(
    scope: JourneyScope, thresholds: tuple[int, ...], frontier: JourneyFrontier, *, force_wave_closed: bool = False
) -> list[dict[str, object]]:
    qualified_count = len(scope.released_words.intersection(scope.score_two_words))
    summaries: list[dict[str, object]] = []
    for wave in grammar_waves(thresholds):
        wave_open = not force_wave_closed and qualified_count >= wave.threshold
        for family in wave.families:
            compatible_words = sum(bool(family.form_keys.intersection(scope.form_keys_by_word.get(word, set()))) for word in scope.score_two_words)
            state = (
                "available" if family.key in frontier.available_family_keys
                else "waiting_for_wave" if not wave_open
                else "waiting_for_compatible_words"
            )
            summaries.append({
                "key": family.key,
                "label": grammar_family_label(family.key),
                "state": state,
                "compatible_words": compatible_words,
            })
    return summaries


def get_learning_journey_summary(content_path: Path, progress_path: Path) -> dict[str, object]:
    """Describe the current learner's existing journey frontier without changing it."""
    with open_connection(content_path) as connection:
        attach_user_progress(connection, progress_path)
        active_path = connection.execute(
            "SELECT path_key, set_key FROM user_active_learning_path WHERE singleton = 1"
        ).fetchone()
        active_set = connection.execute(
            "SELECT set_key FROM user_active_learning_set WHERE singleton = 1"
        ).fetchone()
        mode = "free_practice"
        mode_label = "Free practice"
        scope_label = "your imported vocabulary"
        active_path_key: str | None = None
        active_set_key: str | None = None
        thresholds = DEFAULT_GRAMMAR_THRESHOLDS
        if active_path is not None:
            path_key, set_key = active_path
            path = connection.execute("SELECT title, grammar_thresholds_json FROM learning_paths WHERE key = ?", (path_key,)).fetchone()
            path_sets = connection.execute("SELECT set_key FROM learning_path_sets WHERE path_key = ? ORDER BY ordinal", (path_key,)).fetchall()
            set_keys = tuple(key for key, in path_sets)
            if path is not None and set_key in set_keys:
                released_set_keys = set_keys[:set_keys.index(set_key) + 1]
                scope = _journey_scope(connection, released_set_keys)
                thresholds = tuple(json.loads(path[1]))
                mode = "learning_path"
                mode_label = "Learning path"
                scope_label = str(path[0])
                active_path_key, active_set_key = path_key, set_key
            else:
                scope = _journey_scope(connection)
        elif active_set is not None:
            active_set_key = active_set[0]
            title = connection.execute("SELECT title FROM learning_sets WHERE key = ?", (active_set_key,)).fetchone()
            scope = _journey_scope(connection, (active_set_key,))
            mode = "learning_set"
            mode_label = "Learning set"
            scope_label = str(title[0]) if title is not None else "your selected learning set"
            qualified = len(scope.meaning_quizzable_words.intersection(scope.score_two_words))
            total = len(scope.meaning_quizzable_words)
            gate = math.ceil(total * 0.7) if total else 0
            thresholds = (1,)
            standalone_gate_open = qualified >= gate
            frontier = calculate_frontier(thresholds, scope.released_words, scope.score_two_words, scope.form_keys_by_word) if standalone_gate_open else JourneyFrontier(0, frozenset(), frozenset())
        else:
            scope = _journey_scope(connection)
            standalone_gate_open = True
        if mode != "learning_set":
            frontier = calculate_frontier(thresholds, scope.released_words, scope.score_two_words, scope.form_keys_by_word)
            standalone_gate_open = True
        qualified = len(scope.released_words.intersection(scope.score_two_words))
        total = len(scope.released_words)
        families = _journey_family_summaries(scope, thresholds, frontier, force_wave_closed=not standalone_gate_open)
        next_threshold = next((wave.threshold for wave in grammar_waves(thresholds) if qualified < wave.threshold), None)
        if mode == "learning_set":
            qualified_meaning_words = len(scope.meaning_quizzable_words.intersection(scope.score_two_words))
            total_meaning_words = len(scope.meaning_quizzable_words)
            next_threshold = math.ceil(total_meaning_words * 0.7) if qualified_meaning_words < math.ceil(total_meaning_words * 0.7) else None
            remaining = max(0, (next_threshold or 0) - qualified_meaning_words) if next_threshold is not None else None
        else:
            remaining = max(0, next_threshold - qualified) if next_threshold is not None else None
        grammar_focus = None
        if mode == "learning_path" and active_path_key is not None:
            focus = get_path_grammar_focus(progress_path, active_path_key)
            if focus is not None:
                grammar_focus = {
                    "key": focus["family_key"],
                    "label": grammar_family_label(str(focus["family_key"])),
                    "attempted_cards": focus["attempted_card_count"],
                    "target_cards": focus["target_card_count"],
                    "ready_to_advance": focus["complete"],
                }
    return {
        "mode": mode,
        "mode_label": mode_label,
        "scope_label": scope_label,
        "active_path_key": active_path_key,
        "active_set_key": active_set_key,
        "base_words": {"total": total, "qualified": qualified, "percent": round((qualified / total * 100) if total else 100, 2)},
        "available_families": [family for family in families if family["state"] == "available"],
        "next_threshold": next_threshold,
        "remaining_score_two_words": remaining,
        "families": families,
        "grammar_focus": grammar_focus,
    }


def _introduced_form_cards(scope: JourneyScope, thresholds: tuple[int, ...]) -> set[tuple[str, str]]:
    """Return form cards that this curriculum has made eligible."""
    frontier = calculate_frontier(thresholds, scope.released_words, scope.score_two_words, scope.form_keys_by_word)
    return {
        (word, form_key)
        for word in scope.mastered_base_words
        for form_key in scope.form_keys_by_word.get(word, set())
        if form_key in frontier.available_form_keys
    }


def _form_progress(
    connection: sqlite3.Connection, scope: JourneyScope, thresholds: tuple[int, ...], words: set[str] | None = None,
) -> dict[str, object]:
    eligible = _introduced_form_cards(scope, thresholds)
    if words is not None:
        eligible = {card for card in eligible if card[0] in words}
    introduced = {
        (base_word, target_form)
        for base_word, target_form in connection.execute(
            "SELECT base_word, target_form FROM user_form_introduction_progress WHERE introduced_at IS NOT NULL"
        )
    }.intersection(eligible)
    total = len(eligible)
    qualified = sum(scope.form_scores.get(card, 0) >= 2 for card in eligible)
    introduced_total = len(introduced)
    introduced_qualified = sum(scope.form_scores.get(card, 0) >= 2 for card in introduced)
    return {
        "total": total,
        "qualified": qualified,
        "percent": round(qualified / total * 100, 2) if total else None,
        "introduced_total": introduced_total,
        "introduced_qualified": introduced_qualified,
        "introduced_percent": round(introduced_qualified / introduced_total * 100, 2) if introduced_total else None,
    }


def _standalone_set_form_cards(scope: JourneyScope) -> set[tuple[str, str]]:
    qualified_base_words = len(scope.meaning_quizzable_words.intersection(scope.score_two_words))
    if scope.meaning_quizzable_words and qualified_base_words / len(scope.meaning_quizzable_words) < 0.7:
        return set()
    return _introduced_form_cards(scope, (1,))


def _learning_set_form_cards(connection: sqlite3.Connection, set_key: str, set_scope: JourneyScope) -> set[tuple[str, str]]:
    """Return form cards introduced for a set in its active curriculum context."""
    active_path = connection.execute(
        "SELECT path_key, set_key FROM user_active_learning_path WHERE singleton = 1"
    ).fetchone()
    if active_path is None:
        return _standalone_set_form_cards(set_scope)

    path_key, active_set_key = active_path
    path = connection.execute(
        "SELECT grammar_thresholds_json FROM learning_paths WHERE key = ?", (path_key,)
    ).fetchone()
    path_sets = connection.execute(
        "SELECT set_key FROM learning_path_sets WHERE path_key = ? ORDER BY ordinal", (path_key,)
    ).fetchall()
    set_keys = tuple(key for key, in path_sets)
    if path is None or set_key not in set_keys:
        return _standalone_set_form_cards(set_scope)

    if active_set_key is None:
        released_set_keys = set_keys
    elif active_set_key in set_keys:
        released_set_keys = set_keys[:set_keys.index(active_set_key) + 1]
    else:
        return _standalone_set_form_cards(set_scope)
    if set_key not in released_set_keys:
        return set()

    path_scope = _journey_scope(connection, released_set_keys)
    return {
        card for card in _introduced_form_cards(path_scope, tuple(json.loads(path[0])))
        if card[0] in set_scope.released_words
    }


def get_practice_context_revision(content_path: Path, progress_path: Path) -> str:
    state = [get_content_revision(content_path)]
    with open_connection(progress_path) as connection:
        user_id = current_user_id()
        path = connection.execute("SELECT path_key, set_key FROM active_learning_path WHERE singleton = 1 AND user_id = ?", (user_id,)).fetchone()
        active_set = connection.execute("SELECT set_key FROM active_learning_set WHERE singleton = 1 AND user_id = ?", (user_id,)).fetchone()
    state.extend(path or ("", "")); state.append(active_set[0] if active_set else "")
    journey = get_active_path_journey(content_path, progress_path)
    if journey is None:
        journey = get_active_set_journey(content_path, progress_path) or get_free_practice_journey(content_path, progress_path)
    if journey is not None:
        state.extend(sorted(journey.released_words))
        state.extend(sorted(journey.frontier.available_form_keys))
    return hashlib.sha256("\0".join(state).encode()).hexdigest()


def get_learning_landmark(content_path: Path, progress_path: Path, landmark_key: str) -> dict[str, object] | None:
    try:
        with open_connection(content_path) as content:
            row = content.execute("SELECT key, target_type, target_key, title, summary, examples_json, details_markdown FROM learning_landmarks WHERE key = ?", (landmark_key,)).fetchone()
    except sqlite3.OperationalError: return None
    if not row: return None
    with open_connection(progress_path) as progress:
        seen = progress.execute("SELECT 1 FROM learning_landmark_progress WHERE landmark_key = ? AND user_id = ?", (landmark_key, current_user_id())).fetchone()
    return {"key": row[0], "target_type": row[1], "target_key": row[2], "title": row[3], "summary": row[4], "examples": [{"finnish": a, "english": b} for a,b in json.loads(row[5])], "details_markdown": row[6], "seen": bool(seen)}


def mark_learning_landmark_seen(content_path: Path, progress_path: Path, landmark_key: str) -> bool:
    if get_learning_landmark(content_path, progress_path, landmark_key) is None: return False
    with open_connection(progress_path) as connection:
        connection.execute("INSERT INTO learning_landmark_progress (user_id, landmark_key, seen_at) VALUES (?, ?, ?) ON CONFLICT(user_id, landmark_key) DO NOTHING", (current_user_id(), landmark_key, _now().isoformat()))
    return True


def get_word_graph_node(content_path: Path, surface: str) -> dict[str, object] | None:
    """Return one authored word-graph node and its immediate children."""
    try:
        with open_connection(content_path) as connection:
            rows = connection.execute(
                """SELECT edges.source, edges.target,
                          EXISTS(SELECT 1 FROM word_graph_edges AS next_edges
                                 WHERE next_edges.source_casefold = edges.target_casefold),
                          vocabulary_meanings.meaning
                   FROM word_graph_edges AS edges
                   LEFT JOIN vocabulary ON vocabulary.finnish = edges.target
                   LEFT JOIN vocabulary_meanings ON vocabulary_meanings.vocabulary_id = vocabulary.id
                   WHERE edges.source_casefold = ?
                   ORDER BY edges.ordinal, vocabulary_meanings.ordinal""",
                (surface.casefold(),),
            ).fetchall()
    except sqlite3.OperationalError:
        return None
    if not rows:
        return None
    children: list[dict[str, object]] = []
    for source, target, navigable, meaning in rows:
        if not children or children[-1]["finnish"] != target:
            children.append({"finnish": target, "meanings": [], "navigable": bool(navigable)})
        if meaning is not None:
            meanings = children[-1]["meanings"]
            assert isinstance(meanings, list)
            meanings.append(meaning)
    return {"finnish": rows[0][0], "children": children}


def get_grammar_guide(content_path: Path, progress_path: Path, guide_key: str) -> dict[str, object] | None:
    """Return one imported grammar guide with its durable seen state."""
    try:
        with open_connection(content_path) as content:
            row = content.execute(
                "SELECT key, kind, title, summary, examples_json, details_markdown FROM grammar_guides WHERE key = ?",
                (guide_key,),
            ).fetchone()
    except sqlite3.OperationalError:
        return None
    if not row:
        return None
    with open_connection(progress_path) as progress:
        seen = progress.execute(
            "SELECT seen_at FROM grammar_guide_progress WHERE guide_key = ? AND user_id = ?", (guide_key, current_user_id())
        ).fetchone()
    with open_connection(content_path) as content:
        target_forms = [form for (form,) in content.execute(
            "SELECT target_form FROM grammar_guide_triggers WHERE guide_key = ? ORDER BY ordinal", (guide_key,)
        )]
    return {
        "key": row[0], "kind": row[1], "title": row[2], "summary": row[3],
        "examples": [{"finnish": finnish, "english": english} for finnish, english in json.loads(row[4])],
        "details_markdown": row[5], "target_forms": target_forms, "seen": bool(seen),
    }


def mark_grammar_guide_seen(content_path: Path, progress_path: Path, guide_key: str) -> bool:
    """Record that a current guide has been acknowledged, without touching card progress."""
    guide = get_grammar_guide(content_path, progress_path, guide_key)
    if guide is None:
        return False
    with open_connection(progress_path) as connection:
        connection.execute(
            "INSERT INTO grammar_guide_progress (user_id, guide_key, seen_at) VALUES (?, ?, ?) ON CONFLICT(user_id, guide_key) DO NOTHING",
            (current_user_id(), guide_key, _now().isoformat()),
        )
    return True


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _score_after(score_before: int, correct: bool) -> int:
    if score_before == 3:
        return 3
    if correct:
        return min(score_before + 1, 3)
    return 1 if score_before == 2 else score_before


def _cooldown_active(last_score_increased_at: str | None, now: datetime, cooldown_minutes: int) -> bool:
    if not last_score_increased_at or cooldown_minutes == 0:
        return False
    increased_at = datetime.fromisoformat(last_score_increased_at)
    return now < increased_at + timedelta(minutes=cooldown_minutes)


def record_answer(
    path: Path,
    card: CardReference,
    attempt_id: str,
    correct: bool,
    cooldown_minutes: int,
    now: datetime | None = None,
) -> dict[str, int | bool]:
    now = now or _now()
    now_text = now.isoformat()
    user_id = current_user_id()
    with open_connection(path) as connection:
        connection.execute("BEGIN IMMEDIATE")
        previous = connection.execute(
            "SELECT correct, score_before, score_after FROM practice_attempts WHERE attempt_id = ? AND user_id = ?", (attempt_id, user_id)
        ).fetchone()
        if previous:
            return {"correct": bool(previous[0]), "score_before": previous[1], "score_after": previous[2]}

        row = connection.execute(
            """SELECT score, last_score_increased_at FROM card_progress
               WHERE user_id = ? AND card_type = ? AND base_word = ? AND target_form = ?""",
            (user_id, card.type, card.base_word, card.target_form),
        ).fetchone()
        score_before = row[0] if row else 0
        score_after = score_before if _cooldown_active(row[1] if row else None, now, cooldown_minutes) else _score_after(score_before, correct)
        increased_at = now_text if score_after > score_before else None
        connection.execute(
            """INSERT INTO card_progress
               (user_id, card_type, base_word, target_form, score, last_practiced_at, last_score_increased_at, attempt_count, correct_count)
               VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
               ON CONFLICT(user_id, card_type, base_word, target_form) DO UPDATE SET
                 score = excluded.score,
                 last_practiced_at = excluded.last_practiced_at,
                 last_score_increased_at = CASE
                   WHEN excluded.score > card_progress.score THEN excluded.last_score_increased_at
                   ELSE card_progress.last_score_increased_at
                 END,
                 attempt_count = card_progress.attempt_count + 1,
                 correct_count = card_progress.correct_count + excluded.correct_count""",
            (user_id, card.type, card.base_word, card.target_form, score_after, now_text, increased_at, int(correct)),
        )
        connection.execute(
            """INSERT INTO practice_attempts
               (user_id, attempt_id, card_type, base_word, target_form, correct, score_before, score_after, answered_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (user_id, attempt_id, card.type, card.base_word, card.target_form, int(correct), score_before, score_after, now_text),
        )
        return {"correct": correct, "score_before": score_before, "score_after": score_after}


def issue_questions(path: Path, questions: list[dict[str, object]]) -> list[dict[str, object]]:
    """Persist grading data for a batch and remove it from its browser payload."""
    now = _now()
    now_text = now.isoformat()
    expiry = (now + timedelta(hours=24)).isoformat()
    user_id = current_user_id()
    with open_connection(path) as connection:
        connection.execute("DELETE FROM issued_questions WHERE user_id = ? AND expires_at <= ?", (user_id, now_text))
        connection.executemany(
            """INSERT OR REPLACE INTO issued_questions
               (question_id, user_id, card_json, options_json, correct_option_id, issued_at, expires_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            [
                (
                    str(question["question_id"]),
                    user_id, json.dumps(question["card"]),
                    json.dumps(question["options"]),
                    str(question["correct_option_id"]),
                    now_text,
                    expiry,
                )
                for question in questions
            ],
        )
    return [
        {
            **{key: value for key, value in question.items() if key != "correct_option_id"},
            "expires_at": expiry,
        }
        for question in questions
    ]


def get_path_base_introduction_batch_count(path: Path, path_key: str, set_key: str) -> int:
    """Return issued batches for the currently focused step of a learning path."""
    with open_connection(path) as connection:
        row = connection.execute(
            """SELECT issued_batch_count FROM path_base_introduction_progress
               WHERE user_id = ? AND path_key = ? AND set_key = ?""",
            (current_user_id(), path_key, set_key),
        ).fetchone()
    return int(row[0]) if row else 0


def record_path_base_introduction_batch(path: Path, path_key: str, set_key: str) -> None:
    """Advance the issued-batch cadence for one active path step."""
    with open_connection(path) as connection:
        connection.execute(
            """INSERT INTO path_base_introduction_progress
               (user_id, path_key, set_key, issued_batch_count)
               VALUES (?, ?, ?, 1)
               ON CONFLICT(user_id, path_key, set_key) DO UPDATE SET
                 issued_batch_count = path_base_introduction_progress.issued_batch_count + 1""",
            (current_user_id(), path_key, set_key),
        )


def get_path_grammar_focus(path: Path, path_key: str) -> dict[str, object] | None:
    with open_connection(path) as connection:
        row = connection.execute(
            """SELECT family_key, started_at, target_card_count, required_form_keys_json
               FROM path_grammar_focus_progress WHERE user_id = ? AND path_key = ?""",
            (current_user_id(), path_key),
        ).fetchone()
        if row is None:
            return None
        family_key, started_at, target_card_count, required_json = row
        attempts = connection.execute(
            """SELECT DISTINCT base_word, target_form FROM practice_attempts
               WHERE user_id = ? AND card_type = 'word_form' AND answered_at >= ?
                 AND target_form IN (SELECT value FROM json_each(?))""",
            (current_user_id(), started_at, required_json),
        ).fetchall()
    attempted_keys = {(str(base), str(form)) for base, form in attempts}
    attempted_forms = {form for _, form in attempted_keys}
    required = tuple(json.loads(required_json))
    return {
        "family_key": str(family_key), "started_at": str(started_at),
        "target_card_count": int(target_card_count), "required_form_keys": required,
        "attempted_card_count": len(attempted_keys),
        "complete": len(attempted_keys) >= int(target_card_count) and set(required).issubset(attempted_forms),
    }


def record_path_grammar_focus(path: Path, path_key: str, family_key: str, target_card_count: int, required_form_keys: tuple[str, ...]) -> None:
    with open_connection(path) as connection:
        connection.execute(
            """INSERT INTO path_grammar_focus_progress
               (user_id, path_key, family_key, started_at, target_card_count, required_form_keys_json)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(user_id, path_key) DO UPDATE SET family_key = excluded.family_key,
                 started_at = excluded.started_at, target_card_count = excluded.target_card_count,
                 required_form_keys_json = excluded.required_form_keys_json""",
            (current_user_id(), path_key, family_key, _now().isoformat(), target_card_count, json.dumps(required_form_keys)),
        )


def record_form_introduction_batch(
    path: Path,
    eligible_form_keys: set[tuple[str, str]],
    introduced_form_keys: set[tuple[str, str]],
) -> None:
    """Record one issued-batch opportunity for eligible new form cards."""
    user_id = current_user_id()
    now_text = _now().isoformat()
    introduced_form_keys = introduced_form_keys.intersection(eligible_form_keys)
    waiting_form_keys = eligible_form_keys - introduced_form_keys
    with open_connection(path) as connection:
        existing_waiting = connection.execute(
            """SELECT base_word, target_form FROM form_introduction_progress
               WHERE user_id = ? AND introduced_at IS NULL""",
            (user_id,),
        ).fetchall()
        connection.executemany(
            """DELETE FROM form_introduction_progress
               WHERE user_id = ? AND base_word = ? AND target_form = ? AND introduced_at IS NULL""",
            (
                (user_id, base_word, target_form)
                for base_word, target_form in existing_waiting
                if (base_word, target_form) not in eligible_form_keys
            ),
        )
        connection.executemany(
            """INSERT INTO form_introduction_progress
               (user_id, base_word, target_form, available_batch_count, available_since, introduced_at)
               VALUES (?, ?, ?, 0, ?, ?)
               ON CONFLICT(user_id, base_word, target_form) DO UPDATE SET
                 introduced_at = COALESCE(form_introduction_progress.introduced_at, excluded.introduced_at)""",
            ((user_id, base_word, target_form, now_text, now_text) for base_word, target_form in introduced_form_keys),
        )
        connection.executemany(
            """INSERT INTO form_introduction_progress
               (user_id, base_word, target_form, available_batch_count, available_since)
               VALUES (?, ?, ?, 1, ?)
               ON CONFLICT(user_id, base_word, target_form) DO UPDATE SET
                 available_batch_count = CASE
                   WHEN form_introduction_progress.introduced_at IS NULL
                   THEN form_introduction_progress.available_batch_count + 1
                   ELSE form_introduction_progress.available_batch_count
                 END""",
            ((user_id, base_word, target_form, now_text) for base_word, target_form in waiting_form_keys),
        )


def answer_issued_question(
    path: Path,
    question_id: str,
    selected_option_id: str,
    attempt_id: str,
    cooldown_minutes: int,
) -> dict[str, int | bool | str]:
    now = _now()
    with open_connection(path) as connection:
        row = connection.execute(
            """SELECT card_json, options_json, correct_option_id, expires_at,
                      answered_attempt_id, answered_selected_option_id
               FROM issued_questions WHERE question_id = ? AND user_id = ?""",
            (question_id, current_user_id()),
        ).fetchone()
    if row is None:
        raise LookupError("Question is unavailable. Load a fresh practice queue.")
    if row[3] <= now.isoformat():
        raise ValueError("Question has expired. Load a fresh practice queue.")
    if row[4] is not None and (row[4] != attempt_id or row[5] != selected_option_id):
        raise ValueError("Question has already been answered. Load a fresh practice queue.")
    option_ids = {option["id"] for option in json.loads(row[1])}
    if selected_option_id not in option_ids:
        raise ValueError("Selected option does not belong to this question.")
    result = record_answer(
        path,
        CardReference(**json.loads(row[0])),
        attempt_id,
        selected_option_id == row[2],
        cooldown_minutes,
    )
    with open_connection(path) as connection:
        connection.execute(
            """UPDATE issued_questions
               SET answered_at = COALESCE(answered_at, ?),
                   answered_attempt_id = COALESCE(answered_attempt_id, ?),
                   answered_selected_option_id = COALESCE(answered_selected_option_id, ?)
               WHERE question_id = ? AND user_id = ?""",
            (now.isoformat(), attempt_id, selected_option_id, question_id, current_user_id()),
        )
    return {**result, "correct_option_id": row[2]}


def clear_issued_questions(path: Path) -> None:
    with open_connection(path) as connection:
        connection.execute("DELETE FROM issued_questions WHERE user_id = ?", (current_user_id(),))


def reset_card(path: Path, card: CardReference) -> int:
    with open_connection(path) as connection:
        connection.execute(
            """UPDATE card_progress SET score = 0
               WHERE user_id = ? AND card_type = ? AND base_word = ? AND target_form = ?""",
            (current_user_id(), card.type, card.base_word, card.target_form),
        )
    return 0


def list_vocabulary(content_path: Path, progress_path: Path, query: str = "", limit: int = 50) -> list[dict[str, object]]:
    """Return current dictionary entries with progress and focus-request state."""
    normalized_query = query.casefold().strip()
    with open_connection(content_path) as connection:
        attach_user_progress(connection, progress_path)
        rows = connection.execute(
            """SELECT vocabulary.finnish, vocabulary_meanings.meaning,
                      COALESCE(card_progress.score, 0), card_progress.last_practiced_at,
                      focus_vocabulary.requested_at
               FROM vocabulary
               JOIN vocabulary_meanings ON vocabulary_meanings.vocabulary_id = vocabulary.id
               LEFT JOIN user_card_progress AS card_progress ON card_progress.card_type = 'vocabulary'
                  AND card_progress.base_word = vocabulary.finnish AND card_progress.target_form = ''
               LEFT JOIN user_focus_vocabulary AS focus_vocabulary ON focus_vocabulary.base_word = vocabulary.finnish
               WHERE vocabulary.meaning_quizzable = 1
               ORDER BY vocabulary.finnish, vocabulary_meanings.ordinal"""
        ).fetchall()
    entries: dict[str, dict[str, object]] = {}
    for finnish, meaning, score, last_practiced_at, requested_at in rows:
        entry = entries.setdefault(finnish, {
            "finnish": finnish,
            "meanings": [],
            "score": score,
            "last_practiced_at": last_practiced_at,
            "focus_requested_at": requested_at,
        })
        entry["meanings"].append(meaning)  # type: ignore[union-attr]
    matches = [
        entry for entry in entries.values()
        if not normalized_query
        or normalized_query in str(entry["finnish"]).casefold()
        or any(normalized_query in meaning.casefold() for meaning in entry["meanings"])
    ]
    return matches[:limit]


def list_focus_words(content_path: Path, progress_path: Path) -> list[dict[str, object]]:
    """Return every outstanding focus request, oldest first."""
    with open_connection(content_path) as connection:
        attach_user_progress(connection, progress_path)
        rows = connection.execute(
            """SELECT vocabulary.finnish, vocabulary_meanings.meaning,
                      COALESCE(card_progress.score, 0), card_progress.last_practiced_at,
                      focus_vocabulary.requested_at
               FROM user_focus_vocabulary AS focus_vocabulary
               JOIN vocabulary ON vocabulary.finnish = focus_vocabulary.base_word
               JOIN vocabulary_meanings ON vocabulary_meanings.vocabulary_id = vocabulary.id
               LEFT JOIN user_card_progress AS card_progress ON card_progress.card_type = 'vocabulary'
                  AND card_progress.base_word = vocabulary.finnish AND card_progress.target_form = ''
               WHERE vocabulary.meaning_quizzable = 1
               ORDER BY focus_vocabulary.requested_at, vocabulary.finnish, vocabulary_meanings.ordinal"""
        ).fetchall()
    entries: dict[str, dict[str, object]] = {}
    for finnish, meaning, score, last_practiced_at, requested_at in rows:
        entry = entries.setdefault(finnish, {
            "finnish": finnish,
            "meanings": [],
            "score": score,
            "last_practiced_at": last_practiced_at,
            "focus_requested_at": requested_at,
        })
        entry["meanings"].append(meaning)  # type: ignore[union-attr]
    return list(entries.values())


def request_focus_word(
    content_path: Path,
    progress_path: Path,
    base_word: str,
    now: datetime | None = None,
) -> dict[str, str]:
    """Persist a one-time request for a current, never-practised vocabulary card."""
    with open_connection(content_path) as content:
        exists = content.execute(
            "SELECT 1 FROM vocabulary WHERE finnish = ? AND meaning_quizzable = 1", (base_word,)
        ).fetchone()
    if not exists:
        raise LookupError("Vocabulary word does not exist in current content")
    with open_connection(progress_path) as connection:
        user_id = current_user_id()
        row = connection.execute(
            """SELECT score, last_practiced_at FROM card_progress
               WHERE user_id = ? AND card_type = 'vocabulary' AND base_word = ? AND target_form = ''""",
            (user_id, base_word),
        ).fetchone()
        if row and (row[0] != 0 or row[1] is not None):
            raise ValueError("Only new, never-practised vocabulary words can be focused")
        existing = connection.execute(
            "SELECT requested_at FROM focus_vocabulary WHERE user_id = ? AND base_word = ?", (user_id, base_word)
        ).fetchone()
        if existing:
            return {"base_word": base_word, "requested_at": existing[0]}
        requested_at = (now or _now()).isoformat()
        connection.execute(
            "INSERT INTO focus_vocabulary (user_id, base_word, requested_at) VALUES (?, ?, ?)", (user_id, base_word, requested_at)
        )
    return {"base_word": base_word, "requested_at": requested_at}


def remove_focus_word(progress_path: Path, base_word: str) -> dict[str, str] | None:
    with open_connection(progress_path) as connection:
        row = connection.execute(
            "SELECT requested_at FROM focus_vocabulary WHERE user_id = ? AND base_word = ?", (current_user_id(), base_word)
        ).fetchone()
        if not row:
            return None
        connection.execute("DELETE FROM focus_vocabulary WHERE user_id = ? AND base_word = ?", (current_user_id(), base_word))
    return {"base_word": base_word, "requested_at": row[0]}


def consume_focus_words(progress_path: Path, base_words: list[str]) -> None:
    if not base_words:
        return
    with open_connection(progress_path) as connection:
        connection.executemany("DELETE FROM focus_vocabulary WHERE user_id = ? AND base_word = ?", ((current_user_id(), word) for word in base_words))


def set_active_learning_set(content_path: Path, progress_path: Path, set_key: str | None) -> str | None:
    """Select one current imported learning set, or clear the selection."""
    if set_key is not None:
        with open_connection(content_path) as content:
            if content.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'learning_sets'").fetchone() is None:
                raise LookupError("Learning set does not exist in current content")
            if content.execute("SELECT 1 FROM learning_sets WHERE key = ?", (set_key,)).fetchone() is None:
                raise LookupError("Learning set does not exist in current content")
    with open_connection(progress_path) as connection:
        user_id = current_user_id()
        active_path = connection.execute(
            "SELECT set_key FROM active_learning_path WHERE singleton = 1 AND user_id = ?", (user_id,)
        ).fetchone()
        if active_path is not None and active_path[0] != set_key:
            connection.execute("DELETE FROM active_learning_path WHERE singleton = 1 AND user_id = ?", (user_id,))
        if set_key is None:
            connection.execute("DELETE FROM active_learning_set WHERE singleton = 1 AND user_id = ?", (user_id,))
        else:
            connection.execute(
                "INSERT INTO active_learning_set (user_id, singleton, set_key) VALUES (?, 1, ?) "
                "ON CONFLICT(user_id, singleton) DO UPDATE SET set_key = excluded.set_key",
                (user_id, set_key),
            )
    return set_key


def _set_active_learning_set(connection: sqlite3.Connection, set_key: str | None) -> None:
    user_id = current_user_id()
    if set_key is None:
        connection.execute("DELETE FROM active_learning_set WHERE singleton = 1 AND user_id = ?", (user_id,))
    else:
        connection.execute(
            "INSERT INTO active_learning_set (user_id, singleton, set_key) VALUES (?, 1, ?) "
            "ON CONFLICT(user_id, singleton) DO UPDATE SET set_key = excluded.set_key",
            (user_id, set_key),
        )


def _path_next_step(content_path: Path, progress_path: Path, path_key: str) -> dict[str, object] | None:
    path = get_learning_path_detail(content_path, progress_path, path_key)
    available = next((step for step in path["steps"] if step["state"] == "available"), None)
    if available is not None:
        return available
    if not path["completed"] and path["steps"]:
        return path["steps"][-1]
    return None


def set_active_learning_path(content_path: Path, progress_path: Path, path_key: str | None) -> dict[str, str | None]:
    """Activate a path and its current step, or leave path-guided practice."""
    if path_key is None:
        with open_connection(progress_path) as connection:
            connection.execute("DELETE FROM active_learning_path WHERE singleton = 1 AND user_id = ?", (current_user_id(),))
            _set_active_learning_set(connection, None)
        return {"path_key": None, "set_key": None}

    next_step = _path_next_step(content_path, progress_path, path_key)
    set_key = str(next_step["key"]) if next_step is not None else None
    with open_connection(progress_path) as connection:
        connection.execute(
            "INSERT INTO active_learning_path (user_id, singleton, path_key, set_key) VALUES (?, 1, ?, ?) "
            "ON CONFLICT(user_id, singleton) DO UPDATE SET path_key = excluded.path_key, set_key = excluded.set_key",
            (current_user_id(), path_key, set_key),
        )
        _set_active_learning_set(connection, set_key)
    return {"path_key": path_key, "set_key": set_key}


def continue_active_learning_path(content_path: Path, progress_path: Path) -> dict[str, str | None]:
    """Move an active path to its next newly available set."""
    with open_connection(progress_path) as connection:
        active_path = connection.execute(
            "SELECT path_key, set_key FROM active_learning_path WHERE singleton = 1 AND user_id = ?", (current_user_id(),)
        ).fetchone()
    if active_path is None:
        raise ValueError("No learning path is active.")

    path_key, current_set_key = active_path
    try:
        next_step = _path_next_step(content_path, progress_path, path_key)
    except LookupError as error:
        raise ValueError("The active learning path is no longer available in current content.") from error
    if next_step is None:
        raise ValueError("This learning path is already complete.")
    if next_step["key"] == current_set_key:
        raise ValueError("Complete the current learning set before continuing this path.")

    set_key = str(next_step["key"])
    with open_connection(progress_path) as connection:
        connection.execute(
            "UPDATE active_learning_path SET set_key = ? WHERE singleton = 1 AND user_id = ?", (set_key, current_user_id())
        )
        _set_active_learning_set(connection, set_key)
    return {"path_key": path_key, "set_key": set_key}


def get_active_path_set_completion_notice(content_path: Path, progress_path: Path) -> dict[str, object] | None:
    """Return the unacknowledged base-word completion milestone for the active path step."""
    try:
        with open_connection(content_path) as connection:
            attach_user_progress(connection, progress_path)
            active_path = connection.execute(
                "SELECT path_key, set_key FROM user_active_learning_path WHERE singleton = 1"
            ).fetchone()
            if active_path is None or active_path[1] is None:
                return None
            path_key, set_key = active_path
            steps = _learning_path_steps(connection, path_key)
            current_step = next((step for step in steps if step["key"] == set_key), None)
            if current_step is None or current_step["state"] != "completed":
                return None
            acknowledged = connection.execute(
                "SELECT 1 FROM user_path_set_completion_notice_progress WHERE path_key = ? AND set_key = ?",
                (path_key, set_key),
            ).fetchone()
            if acknowledged is not None:
                return None
            next_step = next((step for step in steps if step["state"] == "available"), None)
            return {
                "path_key": path_key,
                "set_key": set_key,
                "set_title": current_step["title"],
                "next_set_key": next_step["key"] if next_step is not None else None,
                "next_set_title": next_step["title"] if next_step is not None else None,
            }
    except sqlite3.OperationalError:
        return None


def acknowledge_active_path_set_completion(
    content_path: Path, progress_path: Path, path_key: str, set_key: str,
) -> bool:
    """Acknowledge only the current active path set's valid completion milestone."""
    notice = get_active_path_set_completion_notice(content_path, progress_path)
    if notice is None or notice["path_key"] != path_key or notice["set_key"] != set_key:
        return False
    with open_connection(progress_path) as connection:
        connection.execute(
            """INSERT INTO path_set_completion_notice_progress
               (user_id, path_key, set_key, acknowledged_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(user_id, path_key, set_key) DO NOTHING""",
            (current_user_id(), path_key, set_key, _now().isoformat()),
        )
    return True


def list_learning_sets(content_path: Path, progress_path: Path) -> list[dict[str, object]]:
    """Return imported learning sets with their own introduced-card progress."""
    with open_connection(content_path) as connection:
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'learning_sets'").fetchone() is None:
            return []
        attach_user_progress(connection, progress_path)
        sets = connection.execute(
            "SELECT key, title FROM learning_sets ORDER BY title COLLATE NOCASE, key"
        ).fetchall()
        active_set = connection.execute(
            "SELECT set_key FROM user_active_learning_set WHERE singleton = 1"
        ).fetchone()
        summaries = []
        for key, title in sets:
            scope = _journey_scope(connection, (key,))
            introduced = _learning_set_form_cards(connection, key, scope)
            summaries.append({
                "key": key,
                "title": title,
                "words": {"total": len(scope.released_words), "mastered": len(scope.mastered_base_words)},
                "word_forms": {
                    "total": len(introduced),
                    "mastered": sum(scope.form_scores.get(card, 0) == 3 for card in introduced),
                },
                "active": active_set is not None and active_set[0] == key,
            })
    return summaries


def _learning_path_steps(connection: sqlite3.Connection, path_key: str) -> list[dict[str, object]]:
    path = connection.execute(
        "SELECT grammar_thresholds_json FROM learning_paths WHERE key = ?", (path_key,)
    ).fetchone()
    if path is None:
        return []
    thresholds = tuple(json.loads(path[0]))
    rows = connection.execute(
        """SELECT learning_path_sets.ordinal, learning_sets.key, learning_sets.title,
                  COUNT(DISTINCT CASE WHEN vocabulary.meaning_quizzable = 1 THEN vocabulary.id END),
                  COUNT(DISTINCT CASE WHEN vocabulary.meaning_quizzable = 1
                       AND COALESCE(vocabulary_progress.score, 0) >= 2 THEN vocabulary.id END)
           FROM learning_path_sets
           JOIN learning_sets ON learning_sets.key = learning_path_sets.set_key
           JOIN learning_set_words ON learning_set_words.set_key = learning_sets.key
           JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id
           LEFT JOIN user_card_progress AS vocabulary_progress
             ON vocabulary_progress.card_type = 'vocabulary'
            AND vocabulary_progress.base_word = vocabulary.finnish
            AND vocabulary_progress.target_form = ''
           WHERE learning_path_sets.path_key = ?
           GROUP BY learning_path_sets.ordinal, learning_sets.key, learning_sets.title
           ORDER BY learning_path_sets.ordinal""",
        (path_key,),
    ).fetchall()
    steps: list[dict[str, object]] = []
    preceding_steps_completed = True
    released_set_keys: list[str] = []
    for ordinal, key, title, vocabulary_total, vocabulary_qualified in rows:
        vocabulary_percent = round((vocabulary_qualified / vocabulary_total * 100) if vocabulary_total else 100, 2)
        completed = vocabulary_percent >= 70
        state = "completed" if completed else "available" if preceding_steps_completed else "locked"
        if state != "locked":
            released_set_keys.append(key)
            scope = _journey_scope(connection, tuple(released_set_keys))
            set_words = {
                word for (word,) in connection.execute(
                    """SELECT vocabulary.finnish FROM learning_set_words
                       JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id
                       WHERE learning_set_words.set_key = ?""",
                    (key,),
                )
            }
            form_progress = _form_progress(connection, scope, thresholds, set_words)
        else:
            form_progress = {
                "total": 0, "qualified": 0, "percent": None,
                "introduced_total": 0, "introduced_qualified": 0, "introduced_percent": None,
            }
        steps.append({
            "ordinal": ordinal,
            "key": key,
            "title": title,
            "state": state,
            "vocabulary": {"total": vocabulary_total, "qualified": vocabulary_qualified, "percent": vocabulary_percent},
            "word_forms": form_progress,
        })
        preceding_steps_completed = preceding_steps_completed and completed
    return steps


def _path_form_progress(connection: sqlite3.Connection, path_key: str, steps: list[dict[str, object]]) -> dict[str, object]:
    path = connection.execute(
        "SELECT grammar_thresholds_json FROM learning_paths WHERE key = ?", (path_key,)
    ).fetchone()
    released_set_keys = tuple(step["key"] for step in steps if step["state"] != "locked")
    if path is None or not released_set_keys:
        return {
            "total": 0, "qualified": 0, "percent": None,
            "introduced_total": 0, "introduced_qualified": 0, "introduced_percent": None,
        }
    return _form_progress(
        connection,
        _journey_scope(connection, released_set_keys), tuple(json.loads(path[0]))
    )


def _path_is_complete(steps: list[dict[str, object]], form_progress: dict[str, object]) -> bool:
    return bool(steps) and all(step["state"] == "completed" for step in steps) and (
        form_progress["total"] == 0 or float(form_progress["percent"]) >= 40
    )


def _path_successor(connection: sqlite3.Connection, path_key: str | None) -> dict[str, object] | None:
    if path_key is None:
        return None
    row = connection.execute("SELECT key, title FROM learning_paths WHERE key = ?", (path_key,)).fetchone()
    if row is None:
        return None
    steps = _learning_path_steps(connection, path_key)
    form_progress = _path_form_progress(connection, path_key, steps)
    return {"key": row[0], "title": row[1], "completed": _path_is_complete(steps, form_progress)}


def _path_completion_summary(
    connection: sqlite3.Connection, path_key: str, next_path_key: str | None,
    steps: list[dict[str, object]], form_progress: dict[str, object],
) -> dict[str, object] | None:
    if not _path_is_complete(steps, form_progress):
        return None
    thresholds_row = connection.execute(
        "SELECT grammar_thresholds_json FROM learning_paths WHERE key = ?", (path_key,)
    ).fetchone()
    released_set_keys = tuple(step["key"] for step in steps if step["state"] != "locked")
    scope = _journey_scope(connection, released_set_keys)
    base_words = scope.meaning_quizzable_words
    base_qualified = len(base_words.intersection(scope.score_two_words))
    frontier = calculate_frontier(
        tuple(json.loads(thresholds_row[0])), scope.released_words, scope.score_two_words, scope.form_keys_by_word
    )
    families = _journey_family_summaries(scope, tuple(json.loads(thresholds_row[0])), frontier)
    return {
        "base_words": {
            "total": len(base_words),
            "qualified": base_qualified,
            "percent": round((base_qualified / len(base_words) * 100) if base_words else 100, 2),
        },
        "word_forms": form_progress,
        "available_families": [family for family in families if family["state"] == "available"],
        "successor": _path_successor(connection, next_path_key),
    }


def list_learning_paths(content_path: Path, progress_path: Path) -> list[dict[str, object]]:
    """Return imported learning paths with their live completion summaries."""
    with open_connection(content_path) as connection:
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'learning_paths'").fetchone() is None:
            return []
        attach_user_progress(connection, progress_path)
        paths = connection.execute("SELECT key, title, next_path_key FROM learning_paths ORDER BY title COLLATE NOCASE, key").fetchall()
        active_path = connection.execute(
            "SELECT path_key, set_key FROM user_active_learning_path WHERE singleton = 1"
        ).fetchone()
        summaries = []
        for key, title, next_path_key in paths:
            steps = _learning_path_steps(connection, key)
            form_progress = _path_form_progress(connection, key, steps)
            completed = _path_is_complete(steps, form_progress)
            summaries.append({
                "key": key,
                "title": title,
                "sets": {"total": len(steps), "mastered": sum(step["state"] == "completed" for step in steps)},
                "word_forms": form_progress,
                "completed": completed,
                "next_step": next((step for step in steps if step["state"] == "available"), None),
                "active": active_path is not None and active_path[0] == key,
                "active_set_key": active_path[1] if active_path is not None and active_path[0] == key else None,
                "completion_summary": _path_completion_summary(connection, key, next_path_key, steps, form_progress),
            })
        return summaries


def list_reading_texts(content_path: Path, progress_path: Path) -> list[dict[str, object]]:
    """List generated reading texts and permanently unlock their 70% base milestone."""
    user_id = current_user_id()
    newly_unlocked: list[str] = []
    with open_connection(content_path) as connection:
        attach_user_progress(connection, progress_path)
        try:
            rows = connection.execute(
                """SELECT reading_texts.key, reading_texts.title, reading_texts.learning_path_key,
                          reading_texts.difficulty, reading_text_unlock_progress.unlocked_at,
                          COUNT(DISTINCT CASE WHEN vocabulary.meaning_quizzable = 1 THEN vocabulary.id END),
                          COUNT(DISTINCT CASE WHEN vocabulary.meaning_quizzable = 1
                               AND COALESCE(vocabulary_progress.score, 0) >= 2 THEN vocabulary.id END)
                   FROM reading_texts
                   JOIN learning_path_sets ON learning_path_sets.path_key = reading_texts.learning_path_key
                   JOIN learning_set_words ON learning_set_words.set_key = learning_path_sets.set_key
                   JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id
                   LEFT JOIN user_card_progress AS vocabulary_progress
                     ON vocabulary_progress.card_type = 'vocabulary'
                    AND vocabulary_progress.base_word = vocabulary.finnish
                    AND vocabulary_progress.target_form = ''
                   LEFT JOIN user_reading_text_unlock_progress AS reading_text_unlock_progress
                     ON reading_text_unlock_progress.reading_text_key = reading_texts.key
                   GROUP BY reading_texts.key, reading_texts.title, reading_texts.learning_path_key,
                            reading_texts.difficulty, reading_text_unlock_progress.unlocked_at
                   ORDER BY reading_texts.title COLLATE NOCASE, reading_texts.key"""
            ).fetchall()
        except sqlite3.OperationalError:
            return []
    result: list[dict[str, object]] = []
    for key, title, path_key, difficulty, unlocked_at, total, qualified in rows:
        percent = round((qualified / total * 100) if total else 100, 2)
        unlocked = unlocked_at is not None or percent >= 70
        if unlocked_at is None and unlocked:
            newly_unlocked.append(key)
        result.append({"key": key, "title": title, "path_key": path_key, "difficulty": difficulty,
                       "unlocked": unlocked, "progress": {"total": total, "qualified": qualified, "percent": percent}})
    if newly_unlocked:
        with open_connection(progress_path) as connection:
            connection.executemany(
                """INSERT INTO reading_text_unlock_progress (user_id, reading_text_key, unlocked_at)
                   VALUES (?, ?, ?) ON CONFLICT(user_id, reading_text_key) DO NOTHING""",
                ((user_id, key, _now().isoformat()) for key in newly_unlocked),
            )
    return result


def get_reading_text(content_path: Path, progress_path: Path, key: str) -> dict[str, object]:
    summary = next((item for item in list_reading_texts(content_path, progress_path) if item["key"] == key), None)
    if summary is None:
        raise LookupError("Reading text does not exist")
    if not summary["unlocked"]:
        raise PermissionError("Reading text is locked until 70% base-word mastery")
    with open_connection(content_path) as connection:
        rows = connection.execute(
            """SELECT heading, finnish FROM reading_text_paragraphs
               WHERE reading_text_key = ? ORDER BY ordinal""", (key,)
        ).fetchall()
    return {**summary, "paragraphs": [{"heading": heading, "finnish": finnish} for heading, finnish in rows]}


def get_learning_path_detail(content_path: Path, progress_path: Path, path_key: str) -> dict[str, object]:
    """Return one imported learning path with its ordered, live step progress."""
    with open_connection(content_path) as connection:
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'learning_paths'").fetchone() is None:
            raise LookupError("Learning path does not exist in current content")
        learning_path = connection.execute("SELECT key, title, next_path_key FROM learning_paths WHERE key = ?", (path_key,)).fetchone()
        if learning_path is None:
            raise LookupError("Learning path does not exist in current content")
        attach_user_progress(connection, progress_path)
        steps = _learning_path_steps(connection, path_key)
        form_progress = _path_form_progress(connection, path_key, steps)
        active_path = connection.execute(
            "SELECT set_key FROM user_active_learning_path WHERE singleton = 1 AND path_key = ?", (path_key,)
        ).fetchone()
        return {
            "key": learning_path[0],
            "title": learning_path[1],
            "steps": steps,
            "completed": _path_is_complete(steps, form_progress),
            "word_forms": form_progress,
            "active": active_path is not None,
            "active_set_key": active_path[0] if active_path is not None else None,
            "completion_summary": _path_completion_summary(connection, path_key, learning_path[2], steps, form_progress),
        }


def get_learning_set_detail(content_path: Path, progress_path: Path, set_key: str) -> dict[str, object]:
    """Return one imported learning set with its own introduced-form progress."""
    with open_connection(content_path) as connection:
        if connection.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'learning_sets'").fetchone() is None:
            raise LookupError("Learning set does not exist in current content")
        learning_set = connection.execute(
            "SELECT key, title FROM learning_sets WHERE key = ?", (set_key,)
        ).fetchone()
        if learning_set is None:
            raise LookupError("Learning set does not exist in current content")
        attach_user_progress(connection, progress_path)
        active = connection.execute(
            "SELECT 1 FROM user_active_learning_set WHERE singleton = 1 AND set_key = ?", (set_key,)
        ).fetchone() is not None
        scope = _journey_scope(connection, (set_key,))
        forms_by_word: dict[str, set[str]] = {}
        for word, form_key in _learning_set_form_cards(connection, set_key, scope):
            forms_by_word.setdefault(word, set()).add(form_key)
        member_rows = connection.execute(
            """SELECT vocabulary.id, vocabulary.finnish, vocabulary.meaning_quizzable,
                      COALESCE(vocabulary_progress.score, 0)
               FROM learning_set_words
               JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id
               LEFT JOIN user_card_progress AS vocabulary_progress
                 ON vocabulary_progress.card_type = 'vocabulary'
                AND vocabulary_progress.base_word = vocabulary.finnish
                AND vocabulary_progress.target_form = ''
               WHERE learning_set_words.set_key = ?
               GROUP BY vocabulary.id, vocabulary.finnish, vocabulary.meaning_quizzable, vocabulary_progress.score
               ORDER BY MIN(learning_set_words.rowid)""",
            (set_key,),
        ).fetchall()
        meanings_by_vocabulary_id: dict[int, list[str]] = {}
        for vocabulary_id, meaning in connection.execute(
            """SELECT vocabulary.id, vocabulary_meanings.meaning
               FROM learning_set_words
               JOIN vocabulary ON vocabulary.id = learning_set_words.vocabulary_id
               JOIN vocabulary_meanings ON vocabulary_meanings.vocabulary_id = vocabulary.id
               WHERE learning_set_words.set_key = ?
               ORDER BY learning_set_words.rowid, vocabulary_meanings.ordinal""",
            (set_key,),
        ):
            meanings_by_vocabulary_id.setdefault(vocabulary_id, []).append(meaning)
    return {
        "key": learning_set[0],
        "title": learning_set[1],
        "active": active,
        "words": [
            {
                "finnish": finnish,
                "meanings": meanings_by_vocabulary_id[vocabulary_id],
                "score": 3 if not meaning_quizzable else score,
                "word_forms": {
                    "total": len(forms_by_word.get(finnish, set())),
                    "mastered": sum(
                        scope.form_scores.get((finnish, form_key), 0) == 3
                        for form_key in forms_by_word.get(finnish, set())
                    ),
                },
            }
            for vocabulary_id, finnish, meaning_quizzable, score in member_rows
        ],
    }


def card_exists(content_path: Path, card: CardReference) -> bool:
    if not content_path.exists():
        return False
    with open_connection(content_path) as connection:
        if card.type == "vocabulary":
            return connection.execute(
                "SELECT 1 FROM vocabulary WHERE finnish = ? AND meaning_quizzable = 1", (card.base_word,)
            ).fetchone() is not None
        return connection.execute(
            """SELECT 1 FROM word_forms
               JOIN vocabulary ON vocabulary.id = word_forms.vocabulary_id
               WHERE vocabulary.finnish = ? AND word_forms.card_key = ?""",
            (card.base_word, card.target_form),
        ).fetchone() is not None


def _local_activity(
    progress_path: Path,
    timezone_name: str,
    now: datetime | None = None,
) -> dict[str, object]:
    try:
        local_timezone = ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError as error:
        raise ValueError("timezone must be a valid IANA timezone name") from error

    now = now or _now()
    today = now.astimezone(local_timezone).date()
    first_day = today - timedelta(days=13)
    start = datetime.combine(first_day, time.min, tzinfo=local_timezone).astimezone(timezone.utc)
    end = datetime.combine(today + timedelta(days=1), time.min, tzinfo=local_timezone).astimezone(timezone.utc)
    daily: dict[date, dict[str, object]] = {
        first_day + timedelta(days=offset): {
            "attempts": 0,
            "correct": 0,
            "cards": set(),
            "score_increases": 0,
            "newly_mastered": 0,
        }
        for offset in range(14)
    }
    with open_connection(progress_path) as connection:
        user_id = current_user_id()
        rows = connection.execute(
            """SELECT card_type, base_word, target_form, correct, score_before, score_after, answered_at
               FROM practice_attempts WHERE user_id = ? AND answered_at >= ? AND answered_at < ?""",
            (user_id, start.isoformat(), end.isoformat()),
        )
        for card_type, base_word, target_form, correct, score_before, score_after, answered_at in rows:
            local_day = datetime.fromisoformat(answered_at).astimezone(local_timezone).date()
            record = daily[local_day]
            record["attempts"] = int(record["attempts"]) + 1
            record["correct"] = int(record["correct"]) + correct
            record["cards"].add((card_type, base_word, target_form))  # type: ignore[union-attr]
            record["score_increases"] = int(record["score_increases"]) + int(score_after > score_before)
            record["newly_mastered"] = int(record["newly_mastered"]) + int(score_before < 3 and score_after == 3)

        active_days = {
            datetime.fromisoformat(answered_at).astimezone(local_timezone).date()
            for (answered_at,) in connection.execute(
                "SELECT answered_at FROM practice_attempts WHERE user_id = ? AND answered_at < ?", (user_id, end.isoformat())
            )
        }

    days = []
    for day, record in daily.items():
        attempts = int(record["attempts"])
        correct = int(record["correct"])
        days.append({
            "date": day.isoformat(),
            "attempts": attempts,
            "correct": correct,
            "accuracy_percent": round((correct / attempts * 100) if attempts else 0, 2),
            "unique_cards": len(record["cards"]),
            "score_increases": int(record["score_increases"]),
            "newly_mastered": int(record["newly_mastered"]),
        })

    streak_day = today if today in active_days else today - timedelta(days=1)
    streak_days = 0
    while streak_day in active_days:
        streak_days += 1
        streak_day -= timedelta(days=1)
    return {"today": days[-1], "days": days, "streak_days": streak_days}


def get_stats(
    content_path: Path,
    progress_path: Path,
    timezone_name: str = "UTC",
    now: datetime | None = None,
) -> dict[str, object]:
    return {
        "activity": _local_activity(progress_path, timezone_name, now),
    }
