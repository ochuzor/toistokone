from __future__ import annotations

from collections.abc import Iterable


def _reference(source: str, key: str) -> dict[str, str]:
    return {"source": source, "key": key}


def card_guidance(
    guides: Iterable[dict[str, object]],
    notes: Iterable[dict[str, object]],
    landmarks: Iterable[dict[str, object]],
    score: int,
) -> dict[str, list[dict[str, str]]]:
    """Build the ordered delivery policy for one ordinary practice card."""
    guide_list = list(guides)
    landmark_list = list(landmarks)
    automatic = [
        _reference("landmark", str(landmark["key"]))
        for landmark in landmark_list
        if not bool(landmark.get("seen"))
    ]
    automatic.extend(
        _reference("guide", str(guide["key"]))
        for guide in guide_list
        if not bool(guide.get("seen"))
        and (
            guide.get("kind") == "form"
            or score != 3
            or bool(guide.get("sentence_specific"))
        )
    )
    return {
        "automatic": automatic,
        "on_demand": [
            *(_reference("guide", str(guide["key"])) for guide in guide_list),
            *(_reference("note", str(note["key"])) for note in notes),
        ],
        "landmark_reminders": [
            _reference("landmark", str(landmark["key"])) for landmark in landmark_list
        ],
    }


def sentence_guidance(
    guides: Iterable[dict[str, object]], notes: Iterable[dict[str, object]],
) -> dict[str, list[dict[str, str]]]:
    """Build on-demand sentence help; sentence notes never interrupt reading."""
    guide_list = list(guides)
    return {
        "automatic": [],
        "on_demand": [
            *(_reference("guide", str(guide["key"])) for guide in guide_list),
            *(_reference("note", str(note["key"])) for note in notes),
        ],
        "landmark_reminders": [],
    }


def reading_break_guidance(sentences: Iterable[dict[str, object]]) -> dict[str, list[dict[str, str]]]:
    """Select one unseen sentence-guide introduction in sentence order."""
    automatic: list[dict[str, str]] = []
    seen_keys: set[str] = set()
    for sentence in sentences:
        for guide in sentence.get("grammar_guides", []):
            if not isinstance(guide, dict):
                continue
            key = str(guide["key"])
            if key in seen_keys:
                continue
            seen_keys.add(key)
            if not bool(guide.get("seen")):
                automatic.append(_reference("guide", key))
    return {"automatic": automatic, "on_demand": [], "landmark_reminders": []}


def word_connection_interlude(candidates: Iterable[dict[str, object]]) -> dict[str, object] | None:
    """Choose the least-recently prompted eligible optional connection."""
    candidate_list = list(candidates)
    if not candidate_list:
        return None
    return min(
        candidate_list,
        key=lambda candidate: (
            candidate.get("last_prompted_attempt_count") is not None,
            candidate.get("last_prompted_attempt_count") or -1,
            str(candidate.get("last_prompted_at") or ""),
            str(candidate["key"]),
        ),
    )
