"""The 500-word script limit belongs to Keywords Mode only (owner, 2026-11-12).

A keywords-only project (``projects.source_type == "topic"``) is held to ``MAX_SCRIPT_WORDS``; a PDF
project - PDF, PDF + keywords, scanned PDF - has no word limit at all and is bounded by its 50 MB /
50-page upload limits and the claim checks. The mode is always read from the project record.

These tests drive the real services against the test database with a stand-in writer (no provider is
called), and check the stored text.
"""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from edutoon.core.config import get_settings
from edutoon.core.errors import ConflictError, ValidationError
from edutoon.domain.script_words import (
    check_word_limit,
    word_limit_applies,
    word_limit_for,
)
from edutoon.repositories import jobs as jobs_repo
from edutoon.repositories import project_topics as project_topics_repo
from edutoon.repositories import scripts as scripts_repo
from edutoon.services import render as render_service
from edutoon.services import script_audio as script_audio_service
from edutoon.services import scripts as scripts_service
from edutoon.services import storyboard as storyboard_service
from edutoon.services import topic_coverage as coverage_service
from edutoon.services.script_word_limit import OVER_LIMIT_REASON, limit_for_project
from tests.test_script_word_limit import (
    LIMIT,
    _generate,
    _keyword_project,
    _legacy_draft,
    _stored_words,
    _topic_prose,
    _words,
)
from tests.test_services_scripts import _project_with_topics, _segment


@pytest.fixture(autouse=True)
def _the_real_limit(monkeypatch):
    monkeypatch.setenv("MAX_SCRIPT_WORDS", str(LIMIT))
    monkeypatch.setenv("MAX_SCRIPT_CORRECTION_ATTEMPTS", "0")
    monkeypatch.setenv("SCRIPT_FIXED_CLOSING", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


# --- the rule itself: decided from the project's mode, nothing else -----------------------------


@pytest.mark.parametrize(
    ("source_type", "limited"),
    [("topic", True), ("pdf", False), ("text", False), ("pptx", False)],
)
def test_only_keywords_mode_is_word_limited(source_type, limited):
    assert word_limit_applies(source_type) is limited
    assert word_limit_for(source_type, 500) == (500 if limited else None)
    assert limit_for_project(source_type) == (get_settings().MAX_SCRIPT_WORDS if limited else None)


def test_a_check_with_no_limit_never_fails_however_long_the_script():
    check = check_word_limit(["word " * 5000], None)
    assert check.within_limit is True
    assert check.limit is None and check.word_count == 5000


# --- Keywords Mode: 500 allowed, more than 500 blocked -----------------------------------------


async def test_keywords_mode_script_of_exactly_500_words_is_allowed(db_session):
    owner, project, topic, _claim = await _keyword_project(db_session)
    script, _ = await _legacy_draft(db_session, owner, project, topic, words=500)

    approved = await scripts_service.approve_script(
        db_session, project_id=project.id, owner_id=owner.id, script_id=script.id
    )

    assert approved.status == "approved"


async def test_keywords_mode_script_over_500_words_is_blocked_at_every_stage(db_session):
    owner, project, topic, _claim = await _keyword_project(db_session)
    draft, _ = await _legacy_draft(db_session, owner, project, topic, words=501)
    with pytest.raises(ConflictError) as approval:
        await scripts_service.approve_script(
            db_session, project_id=project.id, owner_id=owner.id, script_id=draft.id
        )
    assert approval.value.details["reason"] == OVER_LIMIT_REASON
    assert approval.value.details["word_limit"] == LIMIT

    # An over-limit script that was approved by hand (an older one) goes no further either.
    approved, _ = await _legacy_draft(db_session, owner, project, topic, words=501, approved=True)
    for call in (
        script_audio_service.enqueue_synthesis(
            db_session,
            project_id=project.id,
            owner_id=owner.id,
            script_id=approved.id,
            idempotency_key="narrate",
        ),
        storyboard_service.enqueue_storyboard_generation(
            db_session,
            project_id=project.id,
            owner_id=owner.id,
            script_id=approved.id,
            idempotency_key="storyboard",
        ),
        render_service.enqueue_render(
            db_session,
            project_id=project.id,
            owner_id=owner.id,
            script_id=approved.id,
            orientation="horizontal",
            quality="high",
            idempotency_key="render",
        ),
    ):
        with pytest.raises(ConflictError) as refused:
            await call
        assert refused.value.details["reason"] == OVER_LIMIT_REASON


# --- PDF Mode: no word limit --------------------------------------------------------------------


async def _pdf_project_in_mode(db_session, mode: str, **project_fields):
    """A PDF project, plain (``pdf_only``) or with typed keywords as well (``pdf_plus_keywords``).
    Both are ``source_type: pdf``; the keywords are topics the owner added."""
    owner, project, [topic], claims = await _project_with_topics(
        db_session, [("A topic", ["A verified fact."])], **project_fields
    )
    assert project.source_type == "pdf"
    if mode == "pdf_plus_keywords":
        await project_topics_repo.create(
            db_session,
            project_id=project.id,
            title="Index funds",
            status="accepted",
            origin="user",
            position=1,
            keywords=["index funds", "expense ratio"],
        )
    return owner, project, topic, claims


@pytest.mark.parametrize("mode", ["pdf_only", "pdf_plus_keywords"])
@pytest.mark.parametrize("words", [522, 800, 1200, 1500])
async def test_pdf_script_of_any_length_can_be_approved_in_both_pdf_modes(db_session, mode, words):
    owner, project, topic, _claims = await _pdf_project_in_mode(
        db_session, mode, target_duration_ms=480_000
    )
    script, _ = await _legacy_draft(db_session, owner, project, topic, words=words)
    assert await _stored_words(db_session, script.id) == words

    approved = await scripts_service.approve_script(
        db_session, project_id=project.id, owner_id=owner.id, script_id=script.id
    )

    assert approved.status == "approved"
    # Nothing was cut or shortened.
    assert await _stored_words(db_session, script.id) == words


async def test_pdf_mode_long_script_is_not_refused_for_its_length_downstream(db_session):
    """Narration, the storyboard and rendering look at the word count only in Keywords Mode: a long
    PDF script reaches their own prerequisites (voice, measured narration) instead."""
    owner, project, [topic], _claims = await _project_with_topics(
        db_session, [("A topic", ["A verified fact."])], target_duration_ms=480_000
    )
    script, _ = await _legacy_draft(db_session, owner, project, topic, words=800, approved=True)

    async def reason_of(call):
        try:
            await call
        except (ConflictError, ValidationError) as error:
            return (getattr(error, "details", None) or {}).get("reason")
        return None

    reasons = [
        await reason_of(
            script_audio_service.enqueue_synthesis(
                db_session,
                project_id=project.id,
                owner_id=owner.id,
                script_id=script.id,
                idempotency_key="narrate",
            )
        ),
        await reason_of(
            storyboard_service.enqueue_storyboard_generation(
                db_session,
                project_id=project.id,
                owner_id=owner.id,
                script_id=script.id,
                idempotency_key="storyboard",
            )
        ),
        await reason_of(
            render_service.enqueue_render(
                db_session,
                project_id=project.id,
                owner_id=owner.id,
                script_id=script.id,
                orientation="horizontal",
                quality="high",
                idempotency_key="render",
            )
        ),
    ]
    assert OVER_LIMIT_REASON not in reasons


async def test_regression_pdf_project_with_long_target_saves_a_script_longer_than_500_words(
    db_session, monkeypatch
):
    """Generation plans a PDF lesson for its own target, never cuts it to 500 words, and every
    kept passage still cites its verified claim (the claim checks are not touched)."""
    topics_and_claims = [
        (f"Topic {index}", [f"Fact number {index} is stated plainly in the report."])
        for index in range(10)
    ]
    owner, project, topics, claims_by_topic = await _project_with_topics(
        db_session, topics_and_claims, target_duration_ms=480_000
    )
    assert project.source_type == "pdf"
    sections = {}
    for topic, (_, [claim_text]) in zip(topics, topics_and_claims, strict=True):
        claim = claims_by_topic[topic.id][0]
        passage = " ".join(_topic_prose(claim_text, 6))  # about 80 words per topic
        sections[topic.id] = [[_segment(passage, [str(claim.id)])]]

    enq, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    stored = await scripts_repo.list_segments(
        db_session, project_id=project.id, script_id=enq.script.id
    )
    words = len(_words([segment.narration_text for segment in stored]))
    assert words > LIMIT, f"a PDF script must not be held to {LIMIT} words (got {words})"
    word_limit = job.result["word_limit"]
    assert word_limit["limit"] is None
    assert word_limit["truncated"] is False and word_limit["hard_cut"] is False
    assert job.result["word_count"] == words
    # The video-length ceiling is not lifted: the saved script still fits inside it.
    saved = await scripts_repo.get_by_id(db_session, enq.script.id)
    assert saved is not None and saved.status == "draft"
    assert saved.estimated_duration_ms is not None
    assert saved.estimated_duration_ms <= get_settings().MAX_RENDER_DURATION_MS == 600_000
    # Source grounding is unchanged: every passage cites a claim of this project.
    project_claims = {claim.id for claims in claims_by_topic.values() for claim in claims}
    links = await scripts_repo.list_segment_claims_for_script(
        db_session, project_id=project.id, script_id=enq.script.id
    )
    cited_by_segment: dict[UUID, set[UUID]] = {}
    for link in links:
        cited_by_segment.setdefault(link.script_segment_id, set()).add(link.claim_verification_id)
    for segment in stored:
        cited = cited_by_segment.get(segment.id, set())
        assert cited and cited <= project_claims
    # The stored script reads back with no limit and is not flagged over it.
    detail = await scripts_service.assemble_script_detail(
        db_session, project_id=project.id, owner_id=owner.id, script_id=enq.script.id
    )
    assert detail.word_limit is None and detail.word_count == words
    coverage = await coverage_service.get_script_coverage(
        db_session, project_id=project.id, owner_id=owner.id, script_id=enq.script.id
    )
    assert coverage.word_limit is None


async def test_pdf_mode_still_drops_a_passage_citing_a_claim_the_project_does_not_have(
    db_session, monkeypatch
):
    """The claim-verification safeguard is independent of the word limit: a passage that cites an
    invented claim id is not kept as if it were backed."""
    owner, project, [topic], claims_by_topic = await _project_with_topics(
        db_session,
        [("Photosynthesis", ["Plants turn light into stored chemical energy."])],
        target_duration_ms=480_000,
    )
    claim = claims_by_topic[topic.id][0]
    invented = str(uuid4())
    good = " ".join(_topic_prose("Plants turn light into stored chemical energy.", 6))
    sections = {
        topic.id: [[_segment(good, [str(claim.id)]), _segment("Another claim.", [invented])]]
    }

    enq, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    links = await scripts_repo.list_segment_claims_for_script(
        db_session, project_id=project.id, script_id=enq.script.id
    )
    assert all(link.claim_verification_id != UUID(invented) for link in links)
    assert {link.claim_verification_id for link in links} <= {claim.id}


async def test_a_pdf_script_planned_under_the_old_500_limit_reports_no_word_limit_on_read(
    db_session, monkeypatch
):
    """Existing PDF projects carry a job record that says the 500-word limit shaped their script.
    Reading them reports no limit, no truncation and no topic "left out for the word limit"; the
    stored script and the job record are not changed."""
    owner, project, [topic], claims_by_topic = await _project_with_topics(
        db_session,
        [("Photosynthesis", ["Plants turn light into stored chemical energy."])],
        target_duration_ms=480_000,
    )
    claim = claims_by_topic[topic.id][0]
    passage = " ".join(_topic_prose("Plants turn light into stored chemical energy.", 6))
    enq, job, _ = await _generate(
        db_session, monkeypatch, owner, project, {topic.id: [[_segment(passage, [str(claim.id)])]]}
    )
    assert job.status == "succeeded", job.error
    result = dict(job.result)
    result["word_limit"] = {
        **result["word_limit"],
        "limit": 500,
        "truncated": True,
        "topics_cut_ids": [str(topic.id)],
    }
    result["topic_selection"] = {**result["topic_selection"], "word_limited": True}
    await jobs_repo.update(db_session, job_id=job.id, result=result)
    words_before = await _stored_words(db_session, enq.script.id)

    coverage = await coverage_service.get_script_coverage(
        db_session, project_id=project.id, owner_id=owner.id, script_id=enq.script.id
    )

    assert coverage.word_limit is None
    assert coverage.word_limit_truncated is None
    assert coverage.word_limit_topic_ids == ()
    assert await _stored_words(db_session, enq.script.id) == words_before  # nothing was rewritten
    stored_job = await jobs_repo.get_by_id(db_session, job.id)
    assert (
        stored_job is not None and stored_job.result["word_limit"]["limit"] == 500
    )  # history kept


async def test_keywords_coverage_shows_the_current_limit_not_the_one_a_job_recorded(
    db_session, monkeypatch
):
    """The limit displayed is the one ``stored_word_check`` enforces now (``MAX_SCRIPT_WORDS``),
    even when the generation job was planned under another figure; what the job did is still
    reported."""
    owner, project, topic, claim = await _keyword_project(db_session)
    passage = " ".join(_topic_prose(claim.claim_text, 6))
    enq, job, _ = await _generate(
        db_session, monkeypatch, owner, project, {topic.id: [[_segment(passage, [str(claim.id)])]]}
    )
    assert job.status == "succeeded", job.error
    result = dict(job.result)
    result["word_limit"] = {**result["word_limit"], "limit": 300, "truncated": True}
    await jobs_repo.update(db_session, job_id=job.id, result=result)

    coverage = await coverage_service.get_script_coverage(
        db_session, project_id=project.id, owner_id=owner.id, script_id=enq.script.id
    )

    assert coverage.word_limit == LIMIT == limit_for_project("topic")
    assert coverage.word_limit_truncated is True  # generation history, reported as recorded
    reasons = [reason for topic_report in coverage.report.topics for reason in topic_report.reasons]
    assert not any("300-word" in reason for reason in reasons)


# --- the PDF upload limits are unchanged --------------------------------------------------------


def test_the_pdf_upload_limits_are_still_50_mb_and_50_pages():
    settings = get_settings()
    assert settings.MAX_UPLOAD_BYTES == 50 * 1024 * 1024
    assert settings.MAX_PDF_PAGES == 50
