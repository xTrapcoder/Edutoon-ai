"""The fixed opening and the repeated-explanation guard in script generation
(``services.scripts``). The writer and the embeddings are stand-ins.
"""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from edutoon.core.config import get_settings
from edutoon.domain.script_opening import BARE_OPENING
from edutoon.repositories import scripts as scripts_repo
from edutoon.services import scripts as scripts_service
from tests.test_services_scripts import _mock_llm, _project_with_topics, _segment

pytestmark = pytest.mark.provider_mocked

MITOSIS = "Mitosis produces two identical daughter cells."
KNOCKS = "When sunlight hits a cell, it knocks electrons loose, forming an electric current."
PART = "Sunlight hits a cell and knocks electrons loose."
ROOFS = "Panels are often fixed to roofs."
INVERTER = "An inverter changes direct current into alternating current."


@pytest.fixture(autouse=True)
def _fixed_opening_on(monkeypatch):
    monkeypatch.setenv("SCRIPT_FIXED_OPENING", "true")
    monkeypatch.setenv("MAX_SCRIPT_CORRECTION_ATTEMPTS", "0")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class _Embeddings:
    """Two texts about electrons embed alike; every other text is unlike all others."""

    SIZE = 64

    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self._seen: dict[str, int] = {}

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if self.fail:
            raise RuntimeError("no embeddings today")
        vectors = []
        for text in texts:
            axis = 0 if "electrons" in text else self._seen.setdefault(text, len(self._seen) + 1)
            vectors.append([1.0 if i == axis else 0.0 for i in range(self.SIZE)])
        return vectors


async def _generate(
    db_session,
    monkeypatch,
    specs: Sequence[tuple[str, list[str]]],
    narrations: Sequence[str],
    *,
    embeddings=None,
    **project_fields,
):
    owner, project, topics, claims = await _project_with_topics(
        db_session, list(specs), **project_fields
    )
    enq = await scripts_service.enqueue_script_generation(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key="k"
    )
    llm, _outline, _section = _mock_llm(
        monkeypatch,
        sections_by_topic={
            topic.id: [[_segment(narration, [str(claims[topic.id][0].id)])]]
            for topic, narration in zip(topics, narrations, strict=True)
        },
    )
    job = await scripts_service.run_generate_script_job(
        db_session, llm, job_id=enq.job.id, embeddings=embeddings
    )
    assert job.status == "succeeded"
    segments = await scripts_repo.list_segments(
        db_session, project_id=project.id, script_id=enq.script.id
    )
    return job, segments


async def test_a_lesson_that_starts_on_a_fact_is_given_an_opening_naming_its_subject(
    db_session, monkeypatch
):
    job, segments = await _generate(
        db_session, monkeypatch, [("Cell Division", [MITOSIS])], [MITOSIS]
    )

    assert job.result["opening_added"] is True
    assert [s.narration_text for s in segments] == [
        "In this lesson, we will learn about Cell Division.",
        MITOSIS,
    ]
    assert segments[0].topic_id is None


async def test_a_lesson_with_its_own_opening_is_not_given_a_second(db_session, monkeypatch):
    own = f"Today, we will learn about cell division. {MITOSIS}"
    job, segments = await _generate(db_session, monkeypatch, [("Cell Division", [MITOSIS])], [own])

    assert job.result["opening_added"] is False
    assert [s.narration_text for s in segments] == [own]


async def test_the_opening_never_states_a_figure_the_titles_do_not_support(db_session, monkeypatch):
    """A title's own figures are the owner's words; the opening adds nothing to them, and a
    script check that refuses them leaves the opening that names nothing."""
    monkeypatch.setattr(
        scripts_service, "unsupported_tokens", lambda text, *_a, **_k: ["x"] if "42" in text else []
    )
    job, segments = await _generate(db_session, monkeypatch, [("Rule 42", [MITOSIS])], [MITOSIS])

    assert job.result["opening_added"] is True
    assert segments[0].narration_text == BARE_OPENING


async def test_a_very_short_keyword_lesson_keeps_its_opening_inside_the_word_limit(
    db_session, monkeypatch
):
    monkeypatch.setenv("MAX_SCRIPT_WORDS", "30")
    get_settings.cache_clear()
    _job, segments = await _generate(
        db_session,
        monkeypatch,
        [("Cell Division", [MITOSIS])],
        [MITOSIS],
        source_type="topic",
    )

    assert segments[0].narration_text == "In this lesson, we will learn about Cell Division."
    assert sum(len(s.narration_text.split()) for s in segments) <= 30


async def test_overlapping_topics_do_not_narrate_one_explanation_twice(db_session, monkeypatch):
    job, segments = await _generate(
        db_session,
        monkeypatch,
        [("Solar Power", [ROOFS, KNOCKS]), ("How Solar Panels Work", [INVERTER, PART])],
        [f"{ROOFS} {KNOCKS}", f"{PART} {INVERTER}"],
        embeddings=_Embeddings(),
    )

    spoken = " ".join(s.narration_text for s in segments)
    assert spoken.count("electrons") == 1
    assert ROOFS in spoken and INVERTER in spoken
    assert job.result["repeated_explanations"]["available"] is True


async def test_failing_embeddings_never_fail_a_script_and_are_reported(db_session, monkeypatch):
    job, segments = await _generate(
        db_session,
        monkeypatch,
        [("Solar Power", [ROOFS, KNOCKS]), ("How Solar Panels Work", [INVERTER, PART])],
        [f"{ROOFS} {KNOCKS}", f"{PART} {INVERTER}"],
        embeddings=_Embeddings(fail=True),
    )

    assert job.result["repeated_explanations"]["available"] is False
    assert " ".join(s.narration_text for s in segments).count("electrons") == 2


async def test_two_topics_owed_one_fact_are_not_both_given_it(db_session, monkeypatch):
    """Regression (2026-12-06, the pasted-text re-render): two topics under their minimum were
    each topped up with a wording of "no electricity at night"."""
    monkeypatch.setenv("TOPIC_SELECTION_ENABLED", "true")
    monkeypatch.setenv("SCRIPT_TOP_UP_TO_FLOOR", "true")
    get_settings.cache_clear()
    first = "Solar power does not produce electricity at night."
    second = "Solar power cannot produce electricity at night."
    job, segments = await _generate(
        db_session,
        monkeypatch,
        [("Solar Power", [ROOFS, first]), ("Limits of Panels", [INVERTER, second])],
        [ROOFS, INVERTER],
        target_duration_ms=120_000,
    )

    spoken = " ".join(s.narration_text for s in segments)
    assert spoken.count("electricity at night") == 1
    assert job.result["floor_top_ups"]


async def test_a_leftover_that_its_claim_cannot_carry_never_fails_the_script(
    db_session, monkeypatch
):
    job, segments = await _generate(
        db_session,
        monkeypatch,
        [("Solar Power", [ROOFS, INVERTER])],
        [f"{ROOFS} {ROOFS} Truly."],
    )

    assert job.status == "succeeded"
    assert "Truly." in " ".join(s.narration_text for s in segments)
