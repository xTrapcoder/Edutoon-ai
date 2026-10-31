"""A bullet slide carries the heading of its section (2026-10-31): the title of the title card
before it in the same segment, never a word the narration does not say."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np

from edutoon.providers.renderer.compositor import SceneCompositor
from edutoon.services.storyboard import (
    STORYBOARD_RULES_VERSION,
    _capitalised_title,
    _is_fresh,
    _with_section_headings,
)

NARRATION = "For the loss function, we use Sparse Categorical Crossentropy."


def test_an_untitled_bullet_slide_gets_the_title_cards_heading() -> None:
    scenes = [
        ("title_card", {"title": "Loss Function", "subtitle": "Sparse Categorical Crossentropy"}),
        ("bullet_points", {"bullets": ["For the loss function", "We use Sparse Categorical"]}),
    ]

    result = _with_section_headings(scenes, NARRATION)

    assert result[1][1]["title"] == "Loss Function"
    assert result[1][1]["bullets"] == ["For the loss function", "We use Sparse Categorical"]
    assert result[0] == scenes[0]  # the title card itself is untouched


def test_a_bullet_slide_keeps_a_title_it_already_has() -> None:
    scenes = [
        ("title_card", {"title": "Loss Function"}),
        ("bullet_points", {"title": "Loss", "bullets": ["a one", "a two"]}),
    ]

    assert _with_section_headings(scenes, NARRATION)[1][1]["title"] == "Loss"


def test_a_heading_the_narration_does_not_say_is_not_added() -> None:
    scenes = [
        ("title_card", {"title": "Quantum Entanglement"}),
        ("bullet_points", {"bullets": ["For the loss function", "We use Sparse Categorical"]}),
    ]

    assert "title" not in _with_section_headings(scenes, NARRATION)[1][1]


def test_a_bullet_slide_with_no_title_card_before_it_stays_untitled() -> None:
    scenes = [
        ("bullet_points", {"bullets": ["For the loss function", "We use Sparse Categorical"]})
    ]

    assert "title" not in _with_section_headings(scenes, NARRATION)[0][1]


def test_the_heading_is_drawn_on_the_rendered_bullet_card() -> None:
    bullets = ["For the loss function", "We use Sparse Categorical"]

    def frame(content: dict[str, object]) -> np.ndarray:
        compositor = SceneCompositor(
            template="bullet_points",
            content=content,
            orientation="horizontal",
            width=1280,
            height=720,
            duration_ms=6000,
        )
        return np.asarray(compositor.frame(5000.0))

    untitled = frame({"bullets": bullets})
    titled = frame({"title": "Loss Function", "bullets": bullets})

    top = slice(60, 180)  # where the heading sits, above the first bullet
    assert (titled[top] != untitled[top]).any()


# --- a stored set the current rules would build differently is re-run, narration untouched -------


def _stored(template: str, content: dict[str, object], audio_hash: str = "h") -> SimpleNamespace:
    return SimpleNamespace(template=template, content=content, source_audio_content_hash=audio_hash)


def test_a_current_scene_set_is_fresh() -> None:
    existing = [
        _stored(
            "title_card", {"title": "Loss Function", "rules_version": STORYBOARD_RULES_VERSION}
        ),
        _stored(
            "bullet_points",
            {
                "title": "Loss Function",
                "bullets": ["a", "b"],
                "rules_version": STORYBOARD_RULES_VERSION,
            },
        ),
    ]

    assert _is_fresh(existing, expected_count=2, content_hash="h", rebuild_old_rules=True) is True  # type: ignore[arg-type]


def test_a_text_fallback_scene_is_re_attempted() -> None:
    existing = [_stored("bullet_points", {"bullets": ["a", "b"], "provenance_fallback": True})]

    rebuild = _is_fresh(existing, expected_count=1, content_hash="h", rebuild_old_rules=True)
    assert rebuild is False  # type: ignore[arg-type]
    # ...but it is still a complete storyboard: the read model never calls a text scene missing.
    assert _is_fresh(existing, expected_count=1, content_hash="h") is True  # type: ignore[arg-type]


def test_an_untitled_bullet_slide_under_a_title_card_is_rebuilt_with_its_heading() -> None:
    existing = [
        _stored("title_card", {"title": "Loss Function"}),
        _stored("bullet_points", {"bullets": ["a", "b"]}),
    ]

    assert _is_fresh(existing, expected_count=2, content_hash="h", rebuild_old_rules=True) is False  # type: ignore[arg-type]
    assert _is_fresh(existing, expected_count=2, content_hash="h") is True  # type: ignore[arg-type]


def test_a_set_whose_audio_changed_is_still_stale() -> None:
    existing = [_stored("title_card", {"title": "Loss Function"}, audio_hash="old")]

    assert _is_fresh(existing, expected_count=1, content_hash="new") is False  # type: ignore[arg-type]


# --- titles start with a capital ----------------------------------------------------------------


def test_a_lower_case_title_starts_with_a_capital() -> None:
    narration = "Next, we are splitting data into training and test sets."
    scenes = [
        ("title_card", {"title": "splitting data", "subtitle": "into training and test sets"}),
        ("bullet_points", {"bullets": ["training sets", "test sets"]}),
    ]

    result = _with_section_headings(scenes, narration)

    assert result[0][1]["title"] == "Splitting data"
    assert result[0][1]["subtitle"] == "into training and test sets"
    assert result[1][1]["title"] == "Splitting data"  # the bullet slide's heading is the same


def test_an_identifier_or_a_mixed_case_name_keeps_its_case() -> None:
    narration = "We call train_test_split and then use iPhone data."

    assert _capitalised_title({"title": "train_test_split"}, narration) == {
        "title": "train_test_split"
    }
    assert _capitalised_title({"title": "iPhone data"}, narration) == {"title": "iPhone data"}


# --- scenes built under older rules are re-attempted (the rules version) ------------------------


def test_a_scene_set_built_under_an_older_rules_version_is_rebuilt_not_skipped() -> None:
    old = [_stored("title_card", {"title": "Securities"})]
    current = [
        _stored("title_card", {"title": "Securities", "rules_version": STORYBOARD_RULES_VERSION})
    ]

    assert _is_fresh(old, expected_count=1, content_hash="h", rebuild_old_rules=True) is False  # type: ignore[arg-type]
    assert _is_fresh(current, expected_count=1, content_hash="h", rebuild_old_rules=True) is True  # type: ignore[arg-type]
    # The completeness verdict does not depend on it: an older set is still a finished storyboard.
    assert _is_fresh(old, expected_count=1, content_hash="h") is True  # type: ignore[arg-type]
