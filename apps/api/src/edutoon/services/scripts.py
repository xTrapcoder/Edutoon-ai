"""Script Generation Engine - service layer (Phase 7: duration-aware,
topic-scoped generation, replacing SG-4's single whole-project call).

- ``enqueue_script_generation`` - the caller-facing entry point. Verifies
  project ownership, loads the project's *accepted* topics and rejects
  immediately - before any provider call, before any job exists - if there
  are none, or if any of them has zero *supported* claims of its own. The number
  of topics is never a reason to refuse (since 2026-10-27): ``domain.section_plan``
  gives each topic its own section while each can have at least
  ``ABSOLUTE_MIN_SECTION_DURATION_MS`` within ``MAX_SCRIPT_SECTIONS`` sections -
  at the standard floor (``MIN_SECTION_DURATION_MS``) when it fits, in **concise
  coverage** below it - and beyond that joins consecutive topics into shared
  sections (**grouped**), every topic still covered and reported
  (``domain.topic_coverage``). Only once every one of
  those cheap, database-only checks passes does it create a fresh ``pending``
  script and a ``generate_script`` job, its payload freezing exactly which
  accepted topics this run covers. Idempotent on the caller's
  ``Idempotency-Key``: a repeat replays the original (script, job) instead of
  queuing a second run.
- ``run_generate_script_job`` - what the ``worker`` process
  (``edutoon/worker/``) calls after claiming the job. Marks the job
  ``running`` and commits immediately (releasing that row's lock before the
  potentially long generation work begins - see "Progress" below), then:
  plans a lesson outline for the frozen topic set, generates one section per
  topic (split into several ordered sub-sections when a topic's own budget is
  too long for one call - never one enormous call), applies at most one
  bounded duration-correction pass, validates the assembled whole, and
  attaches it to the pending script atomically. Any failure marks both the
  job and the script ``failed`` and leaves any previously ``approved`` script
  completely untouched; it never raises for a generation failure.
- ``assemble_script_detail`` - the read model: a script with its segments
  and, per segment, the verified claims it cites. Citations are batch-loaded
  (two queries total, regardless of segment count).
- ``approve_script`` - the ``draft -> approved`` transition, ownership
  checked, audit-logged.

**Duration.** ``project.target_duration_ms`` is split across accepted topics
by ``domain.script_duration.allocate_topic_budgets`` (a floor plus a share
proportional to each topic's own evidence volume) - the LLM is never asked to
decide durations. The WPM-based ``estimated_duration_ms`` this produces is a
target for a not-yet-real TTS estimate, not a hard contract: if it lands
outside ``SCRIPT_DURATION_TOLERANCE`` of the target, exactly one correction
pass re-generates every section with a rescaled word budget, and the result
is accepted afterwards regardless of the remaining difference. Only
structural and provenance failures reject a script outright.

**Topic scoping.** Each generated section may only cite its own topic's
supported claims (``claim_verifications_repo.list_supported_by_topic``) -
never another topic's, never a hand-typed claim (``topic_id IS NULL``, which
belongs to no topic's section). Every persisted segment's ``topic_id`` is set
by this module from the unit it came from, never taken from the model.

**Progress.** The worker normally runs a whole job inside one transaction,
committed only once the handler returns - which would make any interim
progress write block on (or be invisible until after) that same transaction.
This module instead commits its "running" transition immediately, keeps its
own session free of any write until the single final ``attach_draft`` call,
and reports interim progress (``preparing_outline``, ``generating_topic``,
``correcting_duration``, ``validating_provenance``, ``finalising``) through
short, independent sessions opened from the ``sessionmaker`` the worker
passes in - each one touching only the job's own ``payload``, never a
script/segment/claim-link row, so a progress write can never carry, and can
never block behind, partial script data. ``sessionmaker`` is optional so a
caller that only has a bare session (a direct unit test) simply gets no
interim progress, not an error.

**Atomicity.** A generation's segments live only in memory until
``repositories.scripts.attach_draft`` - one call, one SAVEPOINT - writes the
whole validated script and, in that same SAVEPOINT, supersedes the project's
previous ``draft`` / ``approved`` script (migration 0013: ``pending`` no
longer counts as "active", so the previous script is never touched before
this point). Nothing is ever attached in parts; a failure anywhere before
this call leaves the previous script exactly as it was.

Architecture (CLAUDE.md rules 1, 2, 3): this module is the only script layer
allowed to touch ``providers.llm``; it never issues SQL itself, going
through ``repositories`` for every read and write; every path is project +
owner scoped, and a resource the caller doesn't own is a 404, never a 403.
"""

from __future__ import annotations

import itertools
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from edutoon.core.config import Settings, get_settings
from edutoon.core.errors import (
    ConflictError,
    JobAbandonedError,
    JobError,
    NotFoundError,
    ValidationError,
)
from edutoon.core.pagination import DEFAULT_PAGE_SIZE, Page
from edutoon.domain import general_knowledge as general_knowledge_domain
from edutoon.domain.claim_dedupe import (
    ClaimRef,
    TopicClaims,
    contradictory,
    dedupe_claims_across_topics,
    same_fact,
)
from edutoon.domain.claim_dedupe import content_words as fact_words
from edutoon.domain.evidence_sufficiency import (
    EvidenceAssessment,
    assess_evidence,
    format_clock,
)
from edutoon.domain.generation_settings import MAX_TARGET_DURATION_MS
from edutoon.domain.llm_usage import UsageReport
from edutoon.domain.narration_support import (
    UnsupportedSentence,
    is_recap_or_signpost,
    is_signpost_only,
    restating_claim_index,
    split_sentences,
    without_sentences,
    without_unnamed_examples,
)
from edutoon.domain.repetition import Similarity, drop_repeated_explanations, tells
from edutoon.domain.script import ScriptDraft, ScriptSegmentDraft
from edutoon.domain.script_budget import (
    ms_to_words,
    plan_word_budget,
    planning_tolerance,
    topic_order,
    topics_without_text,
    words_to_ms,
)
from edutoon.domain.script_budget import (
    planned_target_ms as budget_planned_target_ms,
)
from edutoon.domain.script_ceiling import (
    PassageCost,
    pace_percent,
    spoken_ms_lower_bound,
    spoken_ms_upper_bound,
    trim_to_ceiling,
)
from edutoon.domain.script_closing import closing_text, has_closing
from edutoon.domain.script_duration import (
    decide_length_correction,
    max_provider_calls,
    split_topic_budget,
)
from edutoon.domain.script_openers import drop_repeated_openers
from edutoon.domain.script_opening import BARE_OPENING, has_opening, main_titles, opening_text
from edutoon.domain.script_provenance import (
    CONCEPT_TOKEN_KIND,
    GROUNDED_KINDS,
    WEAK_CITATION_COVERAGE,
    GroundingReference,
    UngroundedSegmentError,
    UnsourcedSegmentError,
    filter_and_validate,
    relevant_claim_ids,
    weak_citation_coverage,
)
from edutoon.domain.script_words import (
    ScriptTooLongError,
    check_word_limit,
    count_script_words,
    count_words,
    effective_target_ms,
    is_word_limited,
    truncate_to_word_limit,
)
from edutoon.domain.section_plan import SectionPlan, plan_sections, round_robin_claims
from edutoon.domain.storyboard_provenance import content_words, unsupported_tokens
from edutoon.domain.topic_alignment import AlignmentSegment, off_topic_segments, topic_names
from edutoon.domain.topic_coverage import MEANINGFUL_MIN_MS, is_definition
from edutoon.domain.topic_floor import FloorClaim, plan_top_ups
from edutoon.domain.topic_selection import TopicCandidate, select_topics, selection_budget_ms
from edutoon.domain.topic_tree import (
    accepted_topics,
    review_required_message,
    topics_needing_review,
)
from edutoon.domain.tts_voice import select_voice, voice_pace_percent
from edutoon.providers.embeddings import Embeddings
from edutoon.providers.llm import (
    LLM,
    Claim,
    OutlineTopicBrief,
    ScriptBrief,
    SectionContinuity,
    SectionTopicBrief,
    llm_from_settings,
)
from edutoon.repositories import claim_verifications as claim_verifications_repo
from edutoon.repositories import jobs as jobs_repo
from edutoon.repositories import project_topics as project_topics_repo
from edutoon.repositories import projects as projects_repo
from edutoon.repositories import scripts as scripts_repo
from edutoon.repositories.claim_verifications import ClaimVerificationRecord
from edutoon.repositories.jobs import JobRecord
from edutoon.repositories.project_topics import ProjectTopicRecord
from edutoon.repositories.scripts import ScriptRecord, ScriptSegmentRecord
from edutoon.services import audit_logs as audit_logs_service
from edutoon.services import claim_backing as claim_backing_service
from edutoon.services import general_knowledge as general_knowledge_service
from edutoon.services import instructions as instructions_service
from edutoon.services import keyword_coverage as keyword_coverage_service
from edutoon.services import projects as projects_service
from edutoon.services import script_word_limit, spend_guard
from edutoon.services.job_errors import describe_job_failure
from edutoon.services.llm_usage import new_usage_report, record_call
from edutoon.services.narration_support import SupportLog, unsupported_in
from edutoon.services.text_similarity import TextSimilarity

log = structlog.get_logger()

GENERATE_SCRIPT_JOB_KIND = "generate_script"

AUDIT_ENTITY_TYPE = "script"
AUDIT_ACTION_ENQUEUED = "script.generation_enqueued"
AUDIT_ACTION_APPROVED = "script.approved"
AUDIT_ACTION_RECOVERED = "script.generation_recovered"

STALE_GENERATION_ERROR = (
    "The worker stopped before finishing this script generation, so it was marked as "
    "failed. The previously approved script, if any, was never touched - write a new "
    "version to try again."
)


@dataclass(frozen=True, slots=True)
class ScriptGenerationEnqueued:
    script: ScriptRecord
    job: JobRecord
    replayed: bool


@dataclass(frozen=True, slots=True)
class ScriptSegmentDetail:
    segment: ScriptSegmentRecord
    claims: tuple[ClaimVerificationRecord, ...]


@dataclass(frozen=True, slots=True)
class ScriptDetail:
    script: ScriptRecord
    segments: tuple[ScriptSegmentDetail, ...]
    word_count: int
    """The words of the stored narration, counted by ``domain.script_words.count_words`` - the one
    way of counting, shared with the web app."""
    word_limit: int | None
    """The limit of the project's mode: ``MAX_SCRIPT_WORDS`` in Keywords Mode, ``None`` (no limit)
    for a PDF project."""


# --- enqueue -----------------------------------------------------------------------


async def enqueue_script_generation(
    session: AsyncSession,
    *,
    project_id: UUID,
    owner_id: UUID,
    idempotency_key: str,
    llm_model: str | None = None,
) -> ScriptGenerationEnqueued:
    """Queue a script generation for ``project_id``.

    Raises :class:`~edutoon.core.errors.NotFoundError` if the project isn't
    owned by ``owner_id`` (rule 9). Raises
    :class:`~edutoon.core.errors.ValidationError`, before creating any job or
    making any provider call, if: there is no accepted topic; there are more
    accepted topics than ``MAX_SCRIPT_SECTIONS``; the target duration cannot
    give every accepted topic the ``MIN_SECTION_DURATION_MS`` floor; or any
    accepted topic has zero *supported* claims of its own. A repeat call with
    the same ``idempotency_key`` returns the original result with
    ``replayed=True``. It raises ``ValidationError`` when the project's target is longer than the
    longest video that can be rendered (``MAX_RENDER_DURATION_MS``), and when the verified
    evidence cannot carry
    the project's target duration (``domain.evidence_sufficiency``): a script is never padded.

    The job's payload freezes exactly which accepted topics this run covers
    (their ids, in reading order) - ``run_generate_script_job`` generates for
    this fixed set, not whatever happens to be accepted when it runs, so the
    duration and evidence guarantees just checked here still hold no matter
    when the worker gets to it.

    ``llm_model`` is the model the script is *queued for* (the API passes its
    script client's; ``SCRIPT_LLM_MODEL`` when omitted). The job that writes the
    script records the model it actually ran with, replacing this if they differ.
    """
    project = await projects_service.get_project(session, project_id=project_id, owner_id=owner_id)

    existing_job = await jobs_repo.get_by_idempotency_key(
        session,
        project_id=project_id,
        kind=GENERATE_SCRIPT_JOB_KIND,
        idempotency_key=idempotency_key,
    )
    if existing_job is not None:
        script = await _script_from_job(session, existing_job)
        return ScriptGenerationEnqueued(script=script, job=existing_job, replayed=True)

    await _recover_stale_generations(session, project_id=project_id)

    settings = get_settings()

    # The first paid step is where an unsupported length is refused: a script that could not be
    # rendered would be written, narrated and storyboarded for nothing.
    if project.target_duration_ms > settings.MAX_RENDER_DURATION_MS:
        target = format_clock(project.target_duration_ms)
        ceiling = format_clock(settings.MAX_RENDER_DURATION_MS)
        raise ValidationError(
            f"This project's target of {target} is longer than the longest video that can be "
            f"made today ({ceiling}). Shorten the target in the project's settings, then write "
            "the script."
        )

    topics = await project_topics_repo.list_all_by_project(session, project_id)
    if project.source_type == general_knowledge_domain.SOURCE_TYPE:
        undecided = topics_needing_review(topics)
        if undecided:
            raise ValidationError(review_required_message(len(undecided)))
    eligible = accepted_topics(topics)
    if not eligible:
        raise ValidationError(
            "This project has no accepted topics yet - accept at least one topic "
            "before generating a script."
        )
    # However many topics are accepted, none is refused for its number: the section plan gives each
    # its own section while that still leaves every section the absolute floor, and beyond that
    # shares sections between consecutive topics (domain.section_plan). What each topic actually
    # got is reported per topic (domain.topic_coverage). The one bound is the project's own
    # inventory ceiling, a resource limit on one generation.
    if len(eligible) > settings.MAX_TOPICS_PER_PROJECT:
        raise ValidationError(
            f"This project has {len(eligible)} accepted topics; one script can plan at most "
            f"{settings.MAX_TOPICS_PER_PROJECT} (MAX_TOPICS_PER_PROJECT, a resource ceiling). "
            "Reject some topics or make a second project with the rest."
        )
    if project.target_duration_ms < settings.ABSOLUTE_MIN_SECTION_DURATION_MS:
        raise ValidationError(
            f"A target of {format_clock(project.target_duration_ms)} is shorter than one section "
            "can be. Increase the target duration."
        )

    missing_evidence: list[str] = []
    supported_counts: list[int] = []
    general_knowledge = await general_knowledge_service.applies_to(session, project)
    # A keyword the document never mentions can still have "supported" statements: they are judged
    # against the nearest passages, so they describe neighbouring topics. That is not evidence for
    # the keyword (see domain.keyword_coverage), so such a topic counts as having none.
    uncovered_keywords = (
        {}
        if general_knowledge
        else await keyword_coverage_service.uncovered_keyword_terms(
            session, project_id=project_id, topics=eligible
        )
    )
    for topic in eligible:
        supported = await claim_verifications_repo.list_supported_by_topic(
            session,
            project_id=project_id,
            topic_id=topic.id,
            include_general_knowledge=general_knowledge,
        )
        if topic.id in uncovered_keywords:
            supported = []
        else:
            # A claim whose cited passages do not hold its wording is not something the lesson may
            # say (services.claim_backing).
            supported = (
                await claim_backing_service.keep_backed_claims(
                    session, project_id=project_id, claims=supported
                )
            ).claims
        supported_counts.append(len(supported))
        if not supported:
            missing_evidence.append(topic.title)
    # With topic selection on, an accepted topic nothing verified supports is left out of the
    # lesson and reported as having no evidence (coverage class ``no_evidence``) - never taught from
    # nothing, never silently dropped. The script is refused only when no topic has evidence.
    no_evidence_ids: list[UUID] = []
    if missing_evidence and settings.TOPIC_SELECTION_ENABLED and any(supported_counts):
        no_evidence_ids = [
            topic.id for topic, count in zip(eligible, supported_counts, strict=True) if not count
        ]
        eligible = [topic for topic, count in zip(eligible, supported_counts, strict=True) if count]
        supported_counts = [count for count in supported_counts if count]
        missing_evidence = []
    if missing_evidence:
        names = ", ".join(f"'{title}'" for title in missing_evidence)
        raise ValidationError(
            f"These accepted topics have no verified evidence yet: {names}. Extract "
            "and verify claims for them, or reject them, before generating a script. A keyword "
            "you typed that your document does not cover shows as 'not in your document' under "
            "the keyword coverage: reject it to leave it out of the lesson.",
            # Machine-readable, so a client can name the topics without reading the sentence (a
            # long sentence is not shown by every client).
            details={
                "reason": NO_VERIFIED_EVIDENCE_REASON,
                "topics": missing_evidence[:MAX_TOPICS_NAMED_IN_REFUSAL],
            },
        )

    # Enough evidence for the length asked for? Refused here, from counts alone, before a job or
    # any paid call exists: a script stretched over too little evidence can only repeat itself or
    # invent facts (domain.evidence_sufficiency).
    keywords_word_limit = script_word_limit.limit_for_project(project.source_type)
    assessment = assess_evidence(
        supported_counts,
        # The length the script can actually have: the target, or - in Keywords Mode only - what
        # the word limit allows. A PDF project has no word limit.
        target_duration_ms=(
            effective_target_ms(
                project.target_duration_ms,
                keywords_word_limit,
                settings.SCRIPT_WORDS_PER_MINUTE,
            )
            if keywords_word_limit is not None
            else project.target_duration_ms
        ),
        max_claims_per_topic=settings.MAX_CLAIMS_PER_SECTION,
        ms_per_claim=settings.EVIDENCE_SECONDS_PER_CLAIM * 1000,
    )
    if not assessment.is_sufficient:
        log.info(
            "scripts.evidence_insufficient",
            project_id=str(project_id),
            target_ms=assessment.target_duration_ms,
            defensible_ms=assessment.defensible_duration_ms,
            supported_claims=assessment.supported_claims,
            topics=assessment.topic_count,
        )
        raise ValidationError(
            _insufficient_evidence_message(assessment, settings),
            details={
                "reason": INSUFFICIENT_EVIDENCE_REASON,
                "target_duration_ms": assessment.target_duration_ms,
                "defensible_duration_ms": assessment.defensible_duration_ms,
                "supported_claims": assessment.supported_claims,
                "topic_count": assessment.topic_count,
            },
        )

    await spend_guard.ensure_can_start_provider_job(session, project_id=project_id)

    model = llm_model or settings.SCRIPT_LLM_MODEL

    script = await scripts_repo.create(session, project_id=project_id, llm_model=model)
    job = await jobs_repo.create(
        session,
        project_id=project_id,
        kind=GENERATE_SCRIPT_JOB_KIND,
        payload={
            "script_id": str(script.id),
            "project_id": str(project_id),
            "topic_ids": [str(topic.id) for topic in eligible],
            "no_evidence_topic_ids": [str(topic_id) for topic_id in no_evidence_ids],
        },
        idempotency_key=idempotency_key,
    )
    await audit_logs_service.record_audit_log(
        session,
        action=AUDIT_ACTION_ENQUEUED,
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=script.id,
        project_id=project_id,
        actor_id=owner_id,
        context={"job_id": str(job.id), "accepted_topic_count": len(eligible)},
    )
    return ScriptGenerationEnqueued(script=script, job=job, replayed=False)


def _shortfall_reason(*, short: bool, evidence_limited: bool) -> str | None:
    """Why a script is shorter than its target (see the job result's ``shortfall_reason``)."""
    if not short:
        return None
    return "evidence_limited" if evidence_limited else "writer_short"


INSUFFICIENT_EVIDENCE_REASON = "insufficient_evidence"
"""``error.details.reason`` of the refusal to write a script whose target the verified claims cannot
fill (``details`` also carries the figures, so a client can explain the remedy without parsing the
sentence - a long one is not shown by every client)."""

NO_VERIFIED_EVIDENCE_REASON = "no_verified_evidence"
"""``error.details.reason`` of the refusal to write a script while an accepted topic has no
verified claim."""

MAX_TOPICS_NAMED_IN_REFUSAL = 20

SCRIPT_CEILING_HEADROOM_PERCENT = 5
"""How far under ``MAX_RENDER_DURATION_MS`` a script is kept: an estimate is within a few percent of
the measured narration (2026-10-28: 1-3%), so 5% leaves the finished video under the ceiling - the
same headroom the deck engine plans with."""

TOPIC_FLOOR_MARGIN_PERCENT = 15
"""How far above the coverage report's "meaningful" minimum (``MEANINGFUL_MIN_MS``) fitting a target
keeps every topic's *estimated* narration: measured on 2026-10-29, the real narration of a fitted
two-minute lesson was 7% shorter than its estimate (106.8 s for 115.1 s), so a topic estimated at
exactly 5 s would be heard for less."""

SELECTION_OVERHEAD_MS = 10_000
"""Time kept aside from the target for the lesson's opening and fixed closing when deciding how
many topics fit (twice that with the spoken general-knowledge notice)."""

TOPIC_FLOOR_MS = MEANINGFUL_MIN_MS * (100 + TOPIC_FLOOR_MARGIN_PERCENT) // 100
"""The estimated narration every topic is planned for (``domain.section_plan``: a shared section
gets it per topic) and kept at while a script is fitted to its target
(``domain.script_ceiling``)."""

EVIDENCE_COVERAGE_FLOOR = 0.7
"""The share of a script's claims its narration must already cite before a short script is put down
to the evidence rather than to a writer that covered too little."""


def _insufficient_evidence_message(assessment: EvidenceAssessment, settings: Settings) -> str:
    """Why the evidence cannot carry the target, and what would fix it - written for the owner."""
    target = format_clock(assessment.target_duration_ms)
    defensible = format_clock(assessment.defensible_duration_ms)
    claims = (
        f"{assessment.supported_claims} supported claim"
        f"{'' if assessment.supported_claims == 1 else 's'}"
    )
    topics = f"{assessment.topic_count} accepted topic{'' if assessment.topic_count == 1 else 's'}"
    unused = assessment.supported_claims - assessment.usable_claims
    cap_note = (
        f" ({unused} more than the {settings.MAX_CLAIMS_PER_SECTION} a single topic can use "
        "were not counted)"
        if unused
        else ""
    )
    return (
        f"There is not enough verified evidence for a video of {target}. Your {claims} across "
        f"{topics}{cap_note} can carry about {defensible} of narration; stretching them to "
        f"{target} would mean repeating them or inventing facts, so nothing was generated. Add "
        "more source material and verify more claims, accept more topics, or choose a target "
        f"of {defensible} or shorter."
    )


async def _script_from_job(session: AsyncSession, job: JobRecord) -> ScriptRecord:
    script_id = UUID(job.payload["script_id"])
    script = await scripts_repo.get_by_id_for_project(session, script_id, job.project_id)
    if script is None:  # the job outlived its script - should never happen
        raise NotFoundError(f"Script {script_id} not found.")
    return script


async def _recover_stale_generations(session: AsyncSession, *, project_id: UUID) -> None:
    """Fail any ``generate_script`` job a crashed worker left ``running``, so it cannot
    block the project for ever. Mirrors
    ``topic_extraction._recover_stale_extractions`` /
    ``claim_extraction._recover_stale_extractions`` exactly: this handler also commits
    its "running" transition immediately and releases the job row's claim lock before
    generation begins (see the module docstring, "Progress"), so - like topic and claim
    extraction, unlike every other job kind - a crashed worker leaves nothing holding
    the row. Without this, that job sits ``running`` for ever and (pre-migration-0013)
    would also have permanently blocked a fresh generation via
    ``uq_scripts_project_id_active``.

    A job that is genuinely being worked on is never touched: recovery needs it to be
    older than ``SCRIPT_GENERATION_STALE_AFTER_SECONDS`` *and* not held by a live worker
    (see ``jobs.fail_stale_running``).

    Unlike the extraction services, ``enqueue_script_generation`` does not refuse a
    second concurrent generation (Phase 7 deliberately allows a fresh ``pending``
    generation to coexist with the still-``approved`` script while it runs) - this call
    only recovers abandoned jobs, it never blocks a new one.
    """
    stale_after = get_settings().SCRIPT_GENERATION_STALE_AFTER_SECONDS
    recovered = await jobs_repo.fail_stale_running(
        session,
        project_id=project_id,
        kind=GENERATE_SCRIPT_JOB_KIND,
        stale_after=timedelta(seconds=stale_after),
        error=STALE_GENERATION_ERROR,
    )
    for job in recovered:
        log.warning(
            "scripts.stale_generation_recovered",
            job_id=str(job.id),
            project_id=str(project_id),
            started_at=job.started_at.isoformat() if job.started_at else None,
            stale_after_seconds=stale_after,
        )
        script_id_raw = job.payload.get("script_id")
        if script_id_raw is not None:
            await scripts_repo.set_status(
                session,
                project_id=project_id,
                script_id=UUID(str(script_id_raw)),
                status="failed",
            )
        await audit_logs_service.record_audit_log(
            session,
            action=AUDIT_ACTION_RECOVERED,
            entity_type=AUDIT_ENTITY_TYPE,
            entity_id=job.id,
            project_id=project_id,
            actor_type="system",
            context={"job_id": str(job.id), "stale_after_seconds": stale_after},
        )


# --- run (background job) --------------------------------------------------------


async def run_generate_script_job(
    session: AsyncSession,
    llm: LLM,
    *,
    job_id: UUID,
    sessionmaker: async_sessionmaker[AsyncSession] | None = None,
    embeddings: Embeddings | None = None,
) -> JobRecord:
    """Process one queued ``generate_script`` job end to end.

    Marks it running and commits that immediately - releasing the row's lock
    before generation begins, so interim progress writes (through
    ``sessionmaker``, see the module docstring) never block on it - then:
    plans an outline, generates every topic's section(s), applies at most one
    bounded duration correction, validates the assembled result, and attaches
    it to the pending script. On success the job is ``succeeded`` and the
    script is ``draft``; on *any* failure both are ``failed`` and the error is
    sanitised, and any previously ``approved`` script is untouched (it was
    never superseded - see ``repositories.scripts.attach_draft``). Never
    raises for a generation failure - only :class:`NotFoundError` for a
    ``job_id`` that doesn't exist at all (a caller bug).

    ``embeddings`` lets the script tell an explanation reworded from a new one
    (``domain.repetition``); without it only near-identical wording is recognised.
    """
    job = await jobs_repo.get_by_id(session, job_id)
    if job is None:
        raise NotFoundError(f"Job {job_id} not found.")

    running = await jobs_repo.update(
        session,
        job_id=job.id,
        status="running",
        started_at=datetime.now(UTC),
        attempts=job.attempts + 1,
    )
    assert running is not None  # just fetched by this id
    # Release this row's lock now, before the (potentially long) generation
    # work below - otherwise every progress checkpoint's independent session
    # would simply queue up behind this one until the whole job finished.
    await session.commit()

    project_id = UUID(running.payload["project_id"])
    script_id = UUID(running.payload["script_id"])

    report = new_usage_report()
    try:
        result = await _generate_and_attach(
            session,
            llm,
            project_id=project_id,
            script_id=script_id,
            job_id=running.id,
            payload=running.payload,
            sessionmaker=sessionmaker,
            report=report,
            similarity=TextSimilarity(embeddings),
        )
    except Exception as exc:  # noqa: BLE001 - any failure fails job + script, never raises
        await scripts_repo.set_status(
            session,
            project_id=project_id,
            script_id=script_id,
            status="failed",
            llm_model=llm.model,
        )
        error = describe_job_failure(exc, job_id=running.id, kind=GENERATE_SCRIPT_JOB_KIND)
        # A failed generation still paid for the calls it made: keep their usage.
        return await _mark_job_failed(
            session, job_id=running.id, error=error, result={"usage": report.as_dict()}
        )

    return await _mark_job_succeeded(session, job_id=running.id, result=result)


# --- generation pipeline (Phase 7) ------------------------------------------------


@dataclass(frozen=True, slots=True)
class _SectionUnit:
    """One provider call's worth of section generation: one topic, or - when
    a topic's budget exceeds ``MAX_SECTION_DURATION_MS`` - one ordered
    sub-section of it (``domain.script_duration.split_topic_budget``). Every
    sub-section of one topic shares the same, already-capped claim list.
    """

    topic: ProjectTopicRecord
    claims: tuple[Claim, ...]
    duration_ms: int
    unit_index: int
    unit_count: int
    # A grouped section (``domain.section_plan``) covers several consecutive topics: ``topic`` is
    # the first (its passages are filed under it) and ``members`` all of them, each with the claims
    # it was given. Empty for a section that covers one topic.
    members: tuple[tuple[ProjectTopicRecord, tuple[Claim, ...]], ...] = ()

    @property
    def grouped(self) -> bool:
        return len(self.members) > 1

    @property
    def title(self) -> str:
        """What the section is about, as the writer is told: the topic's title, or the titles of
        every topic a grouped section covers."""
        if not self.grouped:
            return self.topic.title
        titles = [member.title for member, _ in self.members]
        return f"{', '.join(titles[:-1])} and {titles[-1]}"


def _parse_uuid_list(value: object) -> list[UUID]:
    """UUIDs from a job payload list; anything unreadable is skipped (an older job has none)."""
    if not isinstance(value, list):
        return []
    parsed: list[UUID] = []
    for item in value:
        try:
            parsed.append(UUID(str(item)))
        except ValueError:
            continue
    return parsed


def _parse_topic_ids(payload: dict[str, Any]) -> list[UUID]:
    raw = payload.get("topic_ids")
    if not isinstance(raw, list) or not raw:
        raise JobError("The generation job has no valid topic_ids in its payload.")
    try:
        return [UUID(str(item)) for item in raw]
    except (ValueError, AttributeError) as exc:
        raise JobError("The generation job has no valid topic_ids in its payload.") from exc


async def _report_progress(
    sessionmaker: async_sessionmaker[AsyncSession] | None,
    *,
    job_id: UUID,
    base_payload: dict[str, Any],
    stage: str,
    **extra: Any,
) -> None:
    """Report interim progress through a short, independent session - never
    the main generation session, and never anything but the job's own
    ``payload``. A slow or contended progress write can therefore never block
    generation, and can never carry (or block behind) partial script data,
    since nothing is written to ``scripts`` / ``script_segments`` /
    ``script_segment_claims`` until the single final ``attach_draft`` call
    far below. A no-op when ``sessionmaker`` is ``None`` (a caller with only a
    bare session simply gets no interim progress, never an error).
    """
    if sessionmaker is None:
        return
    progress = {"stage": stage, "updated_at": datetime.now(UTC).isoformat(), **extra}
    async with sessionmaker() as progress_session:
        alive = await jobs_repo.record_progress(
            progress_session, job_id=job_id, payload={**base_payload, "progress": progress}
        )
        await progress_session.commit()
    if not alive:
        raise JobAbandonedError


def _as_claims(records: Sequence[ClaimVerificationRecord]) -> tuple[Claim, ...]:
    return tuple(Claim(id=str(claim.id), text=claim.claim_text) for claim in records)


def _build_units(
    plan: SectionPlan,
    topics_by_id: dict[UUID, ProjectTopicRecord],
    claims_by_topic: dict[UUID, list[ClaimVerificationRecord]],
    settings: Settings,
) -> list[_SectionUnit]:
    """One unit per planned section - or several, when a section's budget is longer than one call
    should write (``split_topic_budget``). A section covering one topic is given that topic's claims
    (capped at ``MAX_CLAIMS_PER_SECTION``); a grouped section takes claims from each of its topics
    in turn (``round_robin_claims``), with the cap raised to the number of topics so every one of
    them is in front of the writer."""
    units: list[_SectionUnit] = []
    for section in plan.sections:
        topic = topics_by_id[section.primary]
        if len(section.topic_ids) == 1:
            given = _as_claims(claims_by_topic[topic.id][: settings.MAX_CLAIMS_PER_SECTION])
            members: tuple[tuple[ProjectTopicRecord, tuple[Claim, ...]], ...] = ()
        else:
            members = tuple(
                (topics_by_id[topic_id], _as_claims(claims_by_topic[topic_id]))
                for topic_id in section.topic_ids
            )
            cap = max(settings.MAX_CLAIMS_PER_SECTION, len(members))
            given = tuple(round_robin_claims([claims for _, claims in members], cap))
        chunks = split_topic_budget(
            section.duration_ms, max_section_duration_ms=settings.MAX_SECTION_DURATION_MS
        )
        for index, chunk_ms in enumerate(chunks):
            units.append(
                _SectionUnit(
                    topic=topic,
                    claims=given,
                    duration_ms=chunk_ms,
                    unit_index=index,
                    unit_count=len(chunks),
                    members=members,
                )
            )
    return units


def _uncovered_members(
    unit: _SectionUnit, segments: Sequence[ScriptSegmentDraft]
) -> list[tuple[ProjectTopicRecord, Claim]]:
    """The topics of a grouped section that none of its passages explains - no claim of theirs is
    cited - each with the first of its claims the writer was shown (to read out in repair)."""
    cited = {claim_id for segment in segments for claim_id in segment.claim_ids}
    given = {claim.id for claim in unit.claims}
    missing: list[tuple[ProjectTopicRecord, Claim]] = []
    for member, claims in unit.members:
        if any(claim.id in cited for claim in claims):
            continue
        shown = [claim for claim in claims if claim.id in given] or list(claims)
        if shown:
            missing.append((member, shown[0]))
    return missing


def _repair_segment(
    member: ProjectTopicRecord, claim: Claim, settings: Settings
) -> ScriptSegmentDraft:
    """A passage that reads one verified claim out as it stands, filed under ``member`` - the same
    fully grounded form as the claims fallback (``_claims_as_section``)."""
    text = claim.text.strip()
    text = text if text[-1:] in ".!?" else text + "."
    return ScriptSegmentDraft(
        segment_index=0,
        narration_text=text,
        claim_ids=[claim.id],
        estimated_duration_ms=round(len(text.split()) / settings.SCRIPT_WORDS_PER_MINUTE * 60_000),
        connective=False,
        topic_id=member.id,
    )


def _narrating_voice_pace(language: str, settings: Settings) -> int:
    """How much slower than the calibration voice the voice that narrates ``language`` speaks."""
    selection = select_voice(
        language,  # type: ignore[arg-type]  # validated to Language by ck_projects_language
        en_gb_voice_model=settings.PIPER_VOICE_EN_GB,
        en_in_voice_model=settings.PIPER_VOICE_EN_IN,
        en_in_is_temporary_substitute=settings.PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE,
    )
    return voice_pace_percent(selection.voice_model)


def _topped_up_to_floor(
    segments: list[ScriptSegmentDraft],
    units: Sequence[_SectionUnit],
    settings: Settings,
    extracted: Mapping[UUID, Sequence[Claim]] | None = None,
    similarity: Similarity | None = None,
) -> tuple[list[ScriptSegmentDraft], list[dict[str, object]]]:
    """``segments`` with every single-topic section under ``MIN_TOPIC_EXPLANATION_MS`` given its own
    unnarrated verified claims, each read out as it stands right after the topic's last passage, up
    to the minimum (``domain.topic_floor``); and what was done for each topic under it. Time is the
    quick estimate (``domain.script_ceiling.spoken_ms_lower_bound``), so a topic counted as having
    its minimum really has it once narrated - measured on 2026-10-30, four topics counted at the
    cautious ceiling estimate as reaching 23 s narrated in 19.9-22.2 s. Shared sections keep their
    own rule (``_uncovered_members``).

    ``extracted`` is every topic's own claims as they were extracted and verified for it, before
    ``domain.claim_dedupe`` placed each fact under the topic it fits best. A topic's own claim that
    was placed elsewhere and is narrated nowhere is still the topic's evidence, and is read out
    after the claims it was given - unless it repeats a fact the script already narrates.
    Regression (2026-10-30, "law buddy" v4): "Development Environment Setup" was given 3 of its 8
    verified claims, narrated all 3 in 17.1 s, and was reported short while its Postman, Docker
    and Vercel claims were narrated nowhere."""

    def spoken(segment: ScriptSegmentDraft) -> int:
        return spoken_ms_lower_bound(
            segment.narration_text,
            sentence_pause_ms=settings.PIPER_SENTENCE_PAUSE_MS,
            end_pause_ms=settings.PIPER_SEGMENT_END_PAUSE_MS,
        )

    topics: dict[UUID, ProjectTopicRecord] = {}
    claims_of: dict[UUID, dict[str, Claim]] = {}
    for unit in units:
        if unit.grouped:
            continue
        topics.setdefault(unit.topic.id, unit.topic)
        for claim in unit.claims:
            claims_of.setdefault(unit.topic.id, {}).setdefault(str(claim.id), claim)
    narrated = {str(claim_id) for segment in segments for claim_id in segment.claim_ids}
    text_of = {
        str(claim.id): claim.text
        for claims in [*(unit.claims for unit in units), *(extracted or {}).values()]
        for claim in claims
    }
    spoken_ms: dict[UUID, int] = {}
    last_index: dict[UUID, int] = {}
    for index, segment in enumerate(segments):
        if segment.topic_id in topics:
            spoken_ms[segment.topic_id] = spoken_ms.get(segment.topic_id, 0) + spoken(segment)
            last_index[segment.topic_id] = index
    # A claim is offered to one topic only: the topic it was given keeps it while that topic is
    # itself short; otherwise it may go back to the topic it was extracted for.
    floor_ms = settings.MIN_TOPIC_EXPLANATION_MS
    given_to = {claim_id: topic_id for topic_id, claims in claims_of.items() for claim_id in claims}
    narrated_claims = [text_of[c] for c in sorted(narrated) if c in text_of]
    said = [
        *(text_of[c] for c in sorted(narrated) if c in text_of),
        *(s for segment in segments for s in split_sentences(segment.narration_text)),
    ]

    def told(text: str) -> bool:
        """Whether the script already says this: the same fact by its words, or a sentence or claim
        already said that tells everything ``text`` does."""
        words = fact_words(text)
        return any(
            same_fact(words, fact_words(other)) and not contradictory(text, other)
            for other in narrated_claims
        ) or any(
            tells(other, text, similarity(other, text) if similarity else None) for other in said
        )

    for topic_id in topics:
        for claim in (extracted or {}).get(topic_id, ()):
            claim_id = str(claim.id)
            holder = given_to.get(claim_id)
            if holder == topic_id or claim_id in narrated:
                continue
            if holder is not None and spoken_ms.get(holder, 0) < floor_ms:
                continue
            if told(claim.text):
                continue
            if holder is not None:
                del claims_of[holder][claim_id]
            given_to[claim_id] = topic_id
            claims_of.setdefault(topic_id, {})[claim_id] = claim
    passages: dict[str, ScriptSegmentDraft] = {}
    unused: dict[UUID, list[FloorClaim]] = {}
    for topic_id, claims in claims_of.items():
        for claim_id, claim in claims.items():
            if claim_id in narrated or told(claim.text):
                continue
            passages[claim_id] = _repair_segment(topics[topic_id], claim, settings)
            unused.setdefault(topic_id, []).append(
                FloorClaim(claim_id, spoken(passages[claim_id]), defines=is_definition(claim.text))
            )

    def first_repeat(chosen: Sequence[str]) -> str | None:
        """The first claim of ``chosen`` that repeats one chosen before it."""
        read: list[str] = []
        for claim_id in chosen:
            text = text_of[claim_id]
            if any(
                (same_fact(fact_words(text), fact_words(other)) and not contradictory(text, other))
                or tells(other, text, similarity(other, text) if similarity else None)
                for other in read
            ):
                return claim_id
            read.append(text)
        return None

    # Only a topic that has a passage of its own can be added to in place.
    order = [topic_id for topic_id in topics if topic_id in last_index]
    # Two topics may each be owed a claim and the two claims be one fact, which ``told`` cannot
    # see because neither is in the script yet: the second is withdrawn and the plan made again.
    while True:
        plans = plan_top_ups(order, spoken_ms, unused, floor_ms=settings.MIN_TOPIC_EXPLANATION_MS)
        repeat = first_repeat([claim_id for plan in plans for claim_id in plan.claim_ids])
        if repeat is None:
            break
        unused = {t: [c for c in claims if c.id != repeat] for t, claims in unused.items()}

    added_after: dict[int, list[ScriptSegmentDraft]] = {}
    report: list[dict[str, object]] = []
    for plan in plans:
        topic_id = UUID(str(plan.topic_id))
        added_after[last_index[topic_id]] = [passages[c] for c in plan.claim_ids]
        report.append(
            {
                "topic": topics[topic_id].title,
                "before_ms": plan.before_ms,
                "after_ms": plan.after_ms,
                "claims_added": len(plan.claim_ids),
                "definition_added": any(
                    is_definition(passages[c].narration_text) for c in plan.claim_ids
                ),
                "met": plan.met,
            }
        )
        log.info(
            "scripts.topic_topped_up_to_floor",
            topic=topics[topic_id].title,
            added=len(plan.claim_ids),
            met=plan.met,
        )
    topped: list[ScriptSegmentDraft] = []
    for index, segment in enumerate(segments):
        topped.append(segment)
        topped.extend(added_after.get(index, ()))
    return topped, report


def _final_check_inputs(
    units: Sequence[_SectionUnit],
    extracted: Mapping[UUID, Sequence[Claim]],
    segments: Sequence[ScriptSegmentDraft],
    grounding: GroundingReference,
) -> tuple[set[UUID], dict[UUID, str], GroundingReference]:
    """What the whole-script provenance check may rely on: the claims the writer was given, plus the
    topic's own verified claims that the floor top-up (:func:`_topped_up_to_floor`) read out.

    Regression (2026-10-31, "Fundamentals of Deep Learning", segment 30): claim de-duplication
    places each fact under one topic and removes it from the others, so a duplicate left every
    unit. The top-up may hand such a claim back to the topic it was extracted for; the passage it
    makes cites that claim, but the final check only knew the units' claims, dropped the citation,
    and refused the script with "has no supported citation and is not marked connective".

    Only claims that a segment actually cites, that no unit holds and that are among the claims
    already verified, backed and extracted for a topic are added - never a claim from anywhere
    else. Their text joins the topic's grounding text, so a figure or a name in such a passage is
    held to exactly that claim, as for any other."""
    supported = {UUID(claim.id) for unit in units for claim in unit.claims}
    texts = _claim_texts([claim for unit in units for claim in unit.claims])
    known = {UUID(claim.id): claim for claims in extracted.values() for claim in claims}
    extra_text: dict[UUID | None, list[str]] = {}
    for segment in segments:
        for raw_id in segment.claim_ids:
            claim_id = UUID(raw_id)
            claim = known.get(claim_id)
            if claim is None or claim_id in supported:
                continue
            supported.add(claim_id)
            texts[claim_id] = claim.text
            extra_text.setdefault(segment.topic_id, []).append(claim.text)
    if not extra_text:
        return supported, texts, grounding
    topic_texts = dict(grounding.topic_texts)
    for topic_id, added in extra_text.items():
        topic_texts[topic_id] = " ".join([topic_texts.get(topic_id, ""), *added])
    return supported, texts, replace(grounding, topic_texts=topic_texts)


def _next_topic_title(units: Sequence[_SectionUnit], index: int) -> str | None:
    """The title of the next *different* topic after ``units[index]`` - never
    the next sub-section of the same one, which gets the "continue the same
    topic" framing instead (``providers.llm._format_section_request``).
    """
    current_topic_id = units[index].topic.id
    for later in units[index + 1 :]:
        if later.topic.id != current_topic_id:
            return later.title
    return None


def _tail(text: str, max_chars: int) -> str:
    stripped = " ".join(text.split())
    return stripped if len(stripped) <= max_chars else stripped[-max_chars:].lstrip()


class HollowSectionError(JobError):
    """A section whose passages cite none of the topic's verified claims, even after rewrites."""


MAX_SECTION_REWRITES = 2
"""How many times one section may be rewritten after the script's checks reject it. Bounded: each
rewrite is one more provider call, and a writer that cannot satisfy the checks fails the job."""


def _invalid_segments(
    segments: list[ScriptSegmentDraft],
    unit: _SectionUnit,
    *,
    settings: Settings,
    grounding: GroundingReference | None,
) -> list[tuple[int, Exception]]:
    """Every segment of one section that the script's own checks would reject, with why: the same
    :func:`~edutoon.domain.script_provenance.filter_and_validate` the whole script must pass,
    applied to each segment on its own so that *all* the problems are found, not just the first."""
    supported = {UUID(claim.id) for claim in unit.claims}
    texts = _claim_texts(unit.claims)
    problems: list[tuple[int, Exception]] = []
    for position, segment in enumerate(segments):
        try:
            filter_and_validate(
                ScriptDraft(title="", segments=[segment]),
                supported,
                settings.SCRIPT_WORDS_PER_MINUTE,
                grounding=grounding,
                claim_texts=texts,
            )
        except (UnsourcedSegmentError, UngroundedSegmentError) as exc:
            problems.append((position, exc))
    return problems


HOLLOW_SECTION_CORRECTION = (
    "No passage of this section cites a claim, so the topic is not explained from its verified "
    "claims at all. Explain the topic using its claims and list the claim ids each passage "
    "draws on - only claims that passage actually states."
)


def _claim_texts(claims: Sequence[Claim]) -> dict[UUID, str]:
    return {UUID(claim.id): claim.text for claim in claims}


def _is_hollow(segments: list[ScriptSegmentDraft], claims: Sequence[Claim] = ()) -> bool:
    """A section none of whose passages cites a claim it actually shares wording with. Every
    accepted topic has verified claims, so a section made only of hand-offs says nothing the source
    supports: the topic would be in the script by name and absent in substance. With ``claims``, a
    citation that shares no content word with its passage does not count (it is dropped from the
    script anyway)."""
    texts = _claim_texts(claims)
    for segment in segments:
        cited = [UUID(claim_id) for claim_id in segment.claim_ids]
        if texts:
            cited = list(relevant_claim_ids(segment.narration_text, cited, texts))
        if cited:
            return False
    return True


def _closest_claims(narration_text: str, claims: Sequence[Claim], limit: int = 2) -> list[Claim]:
    """The claims whose wording overlaps ``narration_text`` most, best first; a claim sharing
    nothing is never offered."""
    narration_words = content_words(narration_text)
    scored = [(len(narration_words & content_words(claim.text)), claim) for claim in claims]
    ranked = sorted((pair for pair in scored if pair[0] > 0), key=lambda pair: -pair[0])
    return [claim for _, claim in ranked[:limit]]


def _corrections_for(
    segments: list[ScriptSegmentDraft],
    problems: list[tuple[int, Exception]],
    claims: Sequence[Claim] = (),
) -> list[str]:
    """What to tell the writer was wrong, one line per rejected passage, in plain words: which
    passage (by position and opening words), which rule it broke and what would fix it. The fix is
    never "cite something else to make it pass" - only cite the claims it truly draws on, or take
    the wording out. For a passage without a usable citation the claims whose wording it most
    resembles are named (computed, not guessed), or it is said that none is close."""
    lines: list[str] = []
    for position, exc in problems:
        opening = " ".join(segments[position].narration_text.split()[:10])
        if isinstance(exc, UngroundedSegmentError) and all(
            kind == CONCEPT_TOKEN_KIND for kind, _ in exc.tokens
        ):
            named = ", ".join(f"'{token}'" for _, token in exc.tokens[:5])
            lines.append(
                f'Passage {position + 1} ("{opening} ...") names {named}, but the claims it cites '
                "are about something else of the same kind. Cite only a claim that states what the "
                "passage names, or leave that wording out - never present one concept with "
                "another's claim."
            )
        elif isinstance(exc, UngroundedSegmentError):
            named = ", ".join(f"'{token}'" for _, token in exc.tokens[:5])
            lines.append(
                f'Passage {position + 1} ("{opening} ...") mentions {named}, which none of the '
                "claims contain. Use only wording the claims support; leave those out."
            )
        else:
            if segments[position].claim_ids:
                why = "cites claims that do not say what it says, and is not marked connective"
            else:
                why = "lists no claim ids and is not marked connective"
            closest = _closest_claims(segments[position].narration_text, claims)
            if closest:
                named = " | ".join(f'"{claim.text}"' for claim in closest)
                hint = (
                    f"The claims closest to it are: {named}. "
                    "Cite one only if the passage states it. "
                )
            else:
                hint = "None of the claims is close to it. "
            lines.append(
                f'Passage {position + 1} ("{opening} ...") {why}. {hint}'
                "If it is only an introduction, a transition or an analogy, keep it short, mark it "
                "connective and cite nothing - never cite a claim the passage does not state."
            )
    return lines


def _general_knowledge_notice(topic_id: UUID, settings: Settings) -> ScriptSegmentDraft:
    """The fixed opening segment of a lesson based on general knowledge."""
    words = len(general_knowledge_domain.LESSON_NOTICE.split())
    return ScriptSegmentDraft(
        segment_index=0,
        narration_text=general_knowledge_domain.LESSON_NOTICE,
        claim_ids=[],
        estimated_duration_ms=round(words / settings.SCRIPT_WORDS_PER_MINUTE * 60_000),
        connective=True,
        topic_id=topic_id,
    )


def _lesson_subject(
    topics: Sequence[ProjectTopicRecord], inventory: Mapping[UUID, ProjectTopicRecord]
) -> list[str]:
    """The titles that name what the lesson is about: those of its topics that sit under no other
    topic of the lesson (``domain.script_opening.main_titles``)."""
    lesson = {topic.id for topic in topics}

    def under_another(topic: ProjectTopicRecord) -> bool:
        node, hops = topic.parent_id, 0
        while node is not None and node in inventory and hops < len(inventory):
            if node in lesson:
                return True
            node, hops = inventory[node].parent_id, hops + 1
        return False

    return main_titles([(topic.title, not under_another(topic)) for topic in topics])


def _opening_segment(subject: Sequence[str], settings: Settings) -> ScriptSegmentDraft:
    """The fixed opening of a lesson that does not begin by naming its subject
    (``domain.script_opening``). It belongs to no topic, so it counts towards none."""
    narration = opening_text(subject)
    # Held to the script's own rule, like the fixed closing: no figure or name beyond the titles.
    if unsupported_tokens(narration, " ".join(subject), kinds=GROUNDED_KINDS):
        narration = BARE_OPENING
    return ScriptSegmentDraft(
        segment_index=0,
        narration_text=narration,
        claim_ids=[],
        estimated_duration_ms=round(
            count_words(narration) / settings.SCRIPT_WORDS_PER_MINUTE * 60_000
        ),
        connective=True,
        topic_id=None,
    )


def _closing_segment(
    topics: Sequence[ProjectTopicRecord], settings: Settings
) -> ScriptSegmentDraft:
    """The fixed closing of a lesson that does not end in one (``domain.script_closing``)."""
    titles = [topic.title for topic in topics]
    narration = closing_text(titles)
    # A fixed sentence must never fail a generation: it is held to the script's own rule (no
    # figure or name outside the titles it may mention), and falls back to a closing with no
    # titles at all.
    if unsupported_tokens(narration, " ".join(titles), kinds=GROUNDED_KINDS):
        narration = closing_text([])
    words = len(narration.split())
    return ScriptSegmentDraft(
        segment_index=0,
        narration_text=narration,
        claim_ids=[],
        estimated_duration_ms=round(words / settings.SCRIPT_WORDS_PER_MINUTE * 60_000),
        connective=True,
        topic_id=topics[-1].id,
    )


def _with_text(segment: ScriptSegmentDraft, text: str, settings: Settings) -> ScriptSegmentDraft:
    """``segment`` with new wording and a length estimated from it (rule 5: whole milliseconds)."""
    return replace(
        segment,
        narration_text=text,
        estimated_duration_ms=round(count_words(text) / settings.SCRIPT_WORDS_PER_MINUTE * 60_000),
    )


def _truncate_to_word_limit(
    segments: Sequence[ScriptSegmentDraft],
    *,
    limit: int | None,
    closing_added: bool,
    settings: Settings,
) -> tuple[list[ScriptSegmentDraft], dict[str, object]]:
    """The script's hard word limit (``domain.script_words``), applied last - after the writing,
    the checks, the closing and the length fitting. With ``limit=None`` (any mode but Keywords
    Mode) there is no limit: the script is returned untouched.

    The first ``limit`` words are kept, in their original order, and everything after them is
    removed: whole passages after the cut are dropped and the passage the limit falls in is cut
    straight after its last kept word. Nothing is chosen, reordered, rewritten or added (the
    owner's rule, 2026-11-06). A script already within the limit is returned as it is. The report
    says what was removed; nothing is ever left over the limit.
    """
    if limit is None:
        words = count_script_words([segment.narration_text for segment in segments])
        return list(segments), {
            "limit": None,
            "words_before": words,
            "words_after": words,
            "within_limit": True,
            "truncated": False,
            "words_removed": 0,
            "passages_removed": 0,
            "cut_passage": None,
            "closing_removed": False,
        }
    outcome = truncate_to_word_limit([segment.narration_text for segment in segments], limit)
    kept = [
        segment
        if outcome.cut_passage != index
        else _with_text(segment, outcome.texts[index], settings)
        for index, segment in enumerate(segments[: len(outcome.texts)])
    ]
    return kept, {
        "limit": limit,
        "words_before": outcome.words_before,
        "words_after": outcome.words_after,
        "within_limit": outcome.words_after <= limit,
        "truncated": outcome.truncated,
        "words_removed": outcome.words_removed,
        "passages_removed": outcome.passages_removed,
        "cut_passage": outcome.cut_passage,
        # The fixed closing is the last passage, so a cut script no longer has it.
        "closing_removed": closing_added and outcome.truncated,
    }


def _any_topic_below(
    segments: Sequence[Any], topics: Sequence[ProjectTopicRecord], floor_ms: int
) -> bool:
    """Whether some topic of the lesson has less estimated narration than ``floor_ms`` in the
    saved passages (filed under it). A topic with none counts as below."""
    time_of: dict[UUID, int] = {}
    for segment in segments:
        if segment.topic_id is not None:
            time_of[segment.topic_id] = time_of.get(segment.topic_id, 0) + (
                segment.estimated_duration_ms
            )
    return any(time_of.get(topic.id, 0) < floor_ms for topic in topics)


def _claims_as_section(unit: _SectionUnit, settings: Settings) -> list[ScriptSegmentDraft]:
    """A section made of the topic's verified claims read out as they stand: one passage per claim
    (at most :data:`FALLBACK_CLAIMS_PER_SECTION`), each citing exactly its own claim. Plain, short
    and fully grounded - the fallback when the writer's own wording cannot be supported."""
    segments = []
    for claim in unit.claims[:FALLBACK_CLAIMS_PER_SECTION]:
        words = len(claim.text.split())
        segments.append(
            ScriptSegmentDraft(
                segment_index=0,
                narration_text=claim.text,
                claim_ids=[claim.id],
                estimated_duration_ms=round(words / settings.SCRIPT_WORDS_PER_MINUTE * 60_000),
                connective=False,
                topic_id=unit.topic.id,
            )
        )
    return segments


FALLBACK_CLAIMS_PER_SECTION = 6
"""The most verified claims a fallback section reads out for one topic."""


def _sentence_violates(
    sentence: str,
    segment: ScriptSegmentDraft,
    unit: _SectionUnit,
    *,
    settings: Settings,
    grounding: GroundingReference | None,
) -> str | None:
    """Why ``sentence`` alone breaks the figures-and-names rule (the names it brings in), or
    ``None``. It is checked as a passage of its own, exempt from the citation rule, with the same
    reference every passage is held to."""
    try:
        filter_and_validate(
            ScriptDraft(
                title="", segments=[replace(segment, narration_text=sentence, connective=True)]
            ),
            {UUID(claim.id) for claim in unit.claims},
            settings.SCRIPT_WORDS_PER_MINUTE,
            grounding=grounding,
            claim_texts=_claim_texts(unit.claims),
        )
    except UngroundedSegmentError as exc:
        named = ", ".join(f"'{token}'" for _, token in exc.tokens[:3])
        if all(kind == CONCEPT_TOKEN_KIND for kind, _ in exc.tokens):
            return f"names {named}, which the claims it cites do not state"
        return f"mentions {named}, which none of the verified claims contain"
    return None


async def _without_rule_violations(
    llm: LLM,
    report: UsageReport,
    segments: list[ScriptSegmentDraft],
    problems: list[tuple[int, Exception]],
    *,
    unit: _SectionUnit,
    settings: Settings,
    grounding: GroundingReference | None,
    support: SupportLog | None,
) -> list[ScriptSegmentDraft]:
    """``segments`` with every sentence that still breaks a script rule taken out, then the rest
    judged against the claims like any other text. A passage with no citation goes whole; a passage
    that adds a figure or a name loses only the sentences that add it. Raises the first problem's
    own error if nothing usable is left, so a section with nothing valid in it still fails, saying
    which rule it broke."""
    removals: dict[int, list[UnsupportedSentence]] = {}
    for position, exc in problems:
        segment = segments[position]
        sentences = split_sentences(segment.narration_text)
        found: list[UnsupportedSentence] = []
        if isinstance(exc, UngroundedSegmentError):
            for index, sentence in enumerate(sentences):
                why = _sentence_violates(
                    sentence, segment, unit, settings=settings, grounding=grounding
                )
                if why is not None:
                    found.append(UnsupportedSentence(position=index, text=sentence, reason=why))
        if not found:
            # An uncited passage, or a violation not traceable to one sentence: the passage goes.
            found = [
                UnsupportedSentence(
                    position=index,
                    text=sentence,
                    reason=(
                        "the passage cites no verified claim"
                        if isinstance(exc, UnsourcedSegmentError)
                        else "the passage adds something its claims do not contain"
                    ),
                )
                for index, sentence in enumerate(sentences)
            ]
        removals[position] = found

    # A passage taken out only for citing nothing may still say what one of the section's verified
    # claims says, in other words: such a sentence is read out as that claim instead of being lost.
    # A sentence that adds a figure or a name no claim contains is never replaced.
    cleaned = _without_unsupported(
        segments,
        removals,
        words_per_minute=settings.SCRIPT_WORDS_PER_MINUTE,
        topic=unit.title,
        support=support,
        restate_from=unit.claims,
        restate_positions={
            position for position, exc in problems if isinstance(exc, UnsourcedSegmentError)
        },
        cause="rule",
    )
    if not cleaned or _is_hollow(cleaned, unit.claims):
        raise problems[0][1]
    remaining = _invalid_segments(cleaned, unit, settings=settings, grounding=grounding)
    if remaining:
        raise remaining[0][1]
    if support is not None and support.enabled:
        judged = await _unsupported_by_segment(llm, report, cleaned, unit.claims, support)
        if judged:
            cleaned = _without_unsupported(
                cleaned,
                judged,
                words_per_minute=settings.SCRIPT_WORDS_PER_MINUTE,
                topic=unit.title,
                support=support,
                restate_from=unit.claims,
            )
            if not cleaned or _is_hollow(cleaned, unit.claims):
                raise problems[0][1]
    return cleaned


def _support_corrections(
    segments: list[ScriptSegmentDraft], unsupported: dict[int, list[UnsupportedSentence]]
) -> list[str]:
    """What to tell the writer about sentences no claim supports, one line per sentence: which
    passage, the sentence, and why the checker found no claim for it. The fix is never to cite a
    claim the sentence does not state - only to say what a claim says, or to leave it out."""
    lines: list[str] = []
    for position in sorted(unsupported):
        opening = " ".join(segments[position].narration_text.split()[:8])
        for found in unsupported[position]:
            lines.append(
                f'Passage {position + 1} ("{opening} ...") says "{found.text}" - no verified claim '
                f"supports it ({found.reason.strip().rstrip('.')}). Say only what a claim says, "
                "in the direction it says it, or leave the sentence out."
            )
    return lines


async def _unsupported_by_segment(
    llm: LLM,
    report: UsageReport,
    segments: list[ScriptSegmentDraft],
    claims: Sequence[Claim],
    support: SupportLog,
) -> dict[int, list[UnsupportedSentence]]:
    """For each segment (by position), the sentences no claim of its section supports."""
    found: dict[int, list[UnsupportedSentence]] = {}
    for position, segment in enumerate(segments):
        flagged = await unsupported_in(llm, report, segment.narration_text, claims, support)
        if flagged:
            found[position] = flagged
    return found


def _without_unsupported(
    segments: list[ScriptSegmentDraft],
    unsupported: dict[int, list[UnsupportedSentence]],
    *,
    words_per_minute: int,
    topic: str,
    support: SupportLog | None,
    restate_from: Sequence[Claim] = (),
    restate_positions: set[int] | None = None,
    cause: str = "judge",
) -> list[ScriptSegmentDraft]:
    """``segments`` with the unsupported sentences taken out. A segment left too short to read out
    is dropped. Each removal is recorded on the job's result with its reason and its ``cause``:
    ``judge`` (the AI support judge found no claim for it) or ``rule`` (it broke the script's own
    rules - it cited nothing, or named a figure or name no claim contains). With
    ``restate_positions`` only those segments' sentences may be read out as a claim instead.

    With ``restate_from`` (the section's verified claims), a rejected sentence that is mostly a
    wording of one of them is not simply lost: the claim's own text is read out in its place and
    cited (``domain.narration_support.restating_claim_index``). That is for sentences the judge
    rejected for a flourish; a sentence removed for breaking a script rule is never replaced."""
    flagged_positions = {
        (position, found.position) for position, flagged in unsupported.items() for found in flagged
    }
    said = [
        sentence
        for position, segment in enumerate(segments)
        for index, sentence in enumerate(split_sentences(segment.narration_text))
        if (position, index) not in flagged_positions
    ]
    kept: list[ScriptSegmentDraft] = []
    for position, segment in enumerate(segments):
        flagged = unsupported.get(position)
        if not flagged:
            kept.append(segment)
            continue
        sentences = split_sentences(segment.narration_text)
        removed_positions: list[int] = []
        claim_ids = list(segment.claim_ids)
        may_restate = restate_from and (restate_positions is None or position in restate_positions)
        for found in flagged:
            restated = (
                restating_claim_index(found.text, [c.text for c in restate_from], said)
                if may_restate
                else None
            )
            note = found.reason
            if restated is None:
                removed_positions.append(found.position)
            else:
                claim = restate_from[restated]
                text = claim.text.strip()
                sentences[found.position] = text if text[-1:] in ".!?" else text + "."
                said.append(text)
                if claim.id not in claim_ids:
                    claim_ids.append(claim.id)
                note = (
                    f"{found.reason.strip()} Read out as the verified statement it was "
                    f'closest to: "{text}"'
                )
            if support is not None:
                support.removed.append(
                    {
                        "topic": topic,
                        "sentence": found.text,
                        "reason": note,
                        "cause": cause,
                        "segment_dropped": False,
                        **({"restated": True} if restated is not None else {}),
                    }
                )
        remaining = without_sentences(sentences, removed_positions)
        if remaining is None:
            if support is not None:
                for entry in support.removed[-len(flagged) :]:
                    entry["segment_dropped"] = True
            continue
        words = len(remaining.split())
        kept.append(
            replace(
                segment,
                narration_text=remaining,
                claim_ids=claim_ids,
                estimated_duration_ms=round(words / words_per_minute * 60_000),
            )
        )
    return kept


def _without_unnamed_examples(
    segments: list[ScriptSegmentDraft],
    claims: Sequence[Claim],
    *,
    words_per_minute: int,
    topic: str,
    support: SupportLog | None,
) -> list[ScriptSegmentDraft]:
    """``segments`` with each ", like ..., " example clause taken out whose words no claim of the
    section uses (``domain.narration_support.without_unnamed_examples``); the rest of the sentence
    stays. Each trim is recorded on the job's result."""
    texts = [claim.text for claim in claims]
    cleaned_segments: list[ScriptSegmentDraft] = []
    for segment in segments:
        rebuilt: list[str] = []
        changed = False
        for sentence in split_sentences(segment.narration_text):
            cleaned, removed = without_unnamed_examples(sentence, texts)
            if removed:
                changed = True
                if support is not None:
                    support.trimmed_examples.append(
                        {"topic": topic, "sentence": sentence, "removed": removed}
                    )
            rebuilt.append(cleaned)
        if not changed:
            cleaned_segments.append(segment)
            continue
        text = " ".join(rebuilt)
        cleaned_segments.append(
            replace(
                segment,
                narration_text=text,
                estimated_duration_ms=round(len(text.split()) / words_per_minute * 60_000),
            )
        )
    return cleaned_segments


async def _generate_units(
    llm: LLM,
    brief: ScriptBrief,
    lesson_title: str,
    units: Sequence[_SectionUnit],
    outline_by_topic: dict[UUID, Any],
    settings: Settings,
    *,
    sessionmaker: async_sessionmaker[AsyncSession] | None,
    job_id: UUID,
    payload: dict[str, Any],
    report: UsageReport,
    kind: str,
    grounding: GroundingReference | None = None,
    retries: list[dict[str, object]] | None = None,
    support: SupportLog | None = None,
    repairs: list[dict[str, object]] | None = None,
) -> list[ScriptSegmentDraft]:
    """Generate every unit's section in order, stamping each returned segment
    with its unit's ``topic_id`` (never taken from the model) and carrying
    bounded continuity forward from one unit to the next. Returns the
    segments in generation order (local per-call indices; the caller
    re-indexes across the whole assembled script). Every call's token usage is
    recorded in ``report`` under ``kind`` (``script_section`` for the first pass,
    ``script_correction`` for the bounded correction pass).
    """
    topic_order = list(dict.fromkeys(unit.topic.id for unit in units))
    topic_index_of = {topic_id: index for index, topic_id in enumerate(topic_order)}

    all_segments: list[ScriptSegmentDraft] = []
    previous_topic_title: str | None = None
    previous_tail: str | None = None
    section_start = 0

    for index, unit in enumerate(units):
        if unit.unit_index == 0:
            section_start = len(all_segments)
        await _report_progress(
            sessionmaker,
            job_id=job_id,
            base_payload=payload,
            stage="generating_topic",
            topic_index=topic_index_of[unit.topic.id],
            topic_count=len(topic_order),
            topic_title=unit.title,
            unit_index=unit.unit_index,
            unit_count=unit.unit_count,
        )

        outline_info = outline_by_topic.get(unit.topic.id)
        topic_brief = SectionTopicBrief(
            topic_id=unit.topic.id,
            title=unit.title,
            summary=_unit_summary(unit),
            keywords=_unit_keywords(unit),
            purpose=outline_info.purpose if outline_info else None,
            key_concepts=outline_info.key_concepts if outline_info else (),
        )
        continuity = SectionContinuity(
            lesson_title=lesson_title,
            previous_topic_title=previous_topic_title,
            previous_section_tail=previous_tail,
            next_topic_title=_next_topic_title(units, index),
        )

        async def _write(
            corrections: Sequence[str] = (),
            *,
            unit: _SectionUnit = unit,
            topic_brief: SectionTopicBrief = topic_brief,
            continuity: SectionContinuity = continuity,
        ) -> list[ScriptSegmentDraft]:
            drafted = await record_call(
                report,
                kind,
                llm.compose_script_section(
                    brief,
                    topic_brief,
                    list(unit.claims),
                    continuity,
                    duration_ms=unit.duration_ms,
                    unit_index=unit.unit_index,
                    unit_count=unit.unit_count,
                    max_segments=settings.MAX_SCRIPT_SEGMENTS,
                    max_claims=settings.MAX_CLAIMS_PER_SECTION,
                    words_per_minute=settings.SCRIPT_WORDS_PER_MINUTE,
                    **({"corrections": corrections} if corrections else {}),
                ),
            )
            return [replace(segment, topic_id=unit.topic.id) for segment in drafted]

        async def _assess(
            drafted: list[ScriptSegmentDraft],
            *,
            unit: _SectionUnit = unit,
        ) -> tuple[list[tuple[int, Exception]], bool, dict[int, list[UnsupportedSentence]]]:
            """What is wrong with ``drafted``: the script's own rule violations, a hollow section,
            and - only once those are clean, so no model call is spent on text that will be
            rewritten anyway - the sentences no verified claim of this topic supports."""
            found = _invalid_segments(drafted, unit, settings=settings, grounding=grounding)
            empty = _is_hollow(drafted, unit.claims)
            unsupported: dict[int, list[UnsupportedSentence]] = {}
            if support is not None and support.enabled and not found and not empty:
                unsupported = await _unsupported_by_segment(
                    llm, report, drafted, unit.claims, support
                )
            return found, empty, unsupported

        stamped = await _write()
        problems, hollow, unsupported = await _assess(stamped)
        rewrites = 0
        while (problems or hollow or unsupported) and rewrites < MAX_SECTION_REWRITES:
            # A bounded rewrite, told exactly what was wrong. Nothing is left out and nothing is
            # accepted on the strength of a rewrite: it must pass the very same checks, and if it
            # still does not after the last one the generation fails exactly as it always did.
            rewrites += 1
            corrections = _corrections_for(stamped, problems, unit.claims)
            if hollow:
                corrections.append(HOLLOW_SECTION_CORRECTION)
            corrections.extend(_support_corrections(stamped, unsupported))
            log.warning(
                "scripts.section_rewritten",
                topic=unit.title,
                rejected=len(problems),
                hollow=hollow,
                unsupported=sum(len(found) for found in unsupported.values()),
                rewrite=rewrites,
            )
            if retries is not None:
                retries.append(
                    {
                        "topic": unit.topic.title,
                        "rewrite": rewrites,
                        "rejected_passages": len(problems),
                        "hollow": hollow,
                        "unsupported_sentences": sum(len(found) for found in unsupported.values()),
                        "problems": corrections,
                    }
                )
            if unsupported and support is not None:
                support.rewrites_for_support += 1
            stamped = await _write(corrections)
            problems, hollow, unsupported = await _assess(stamped)
        try:
            if hollow:
                raise HollowSectionError(
                    f"The section written for the topic '{unit.topic.title}' cites none of its "
                    "verified claims, so the topic is not explained from the source. Generate the "
                    "script again."
                )
            if problems:
                # Still breaking a script rule after the bounded rewrites. Nothing that breaks a
                # rule may reach the script - but a section is not thrown away for one sentence:
                # the offending sentences (or an uncited passage) are taken out, what is left is
                # judged, and only if nothing usable remains is the section replaced by its claims
                # (or, with the fallback off, the generation fails with the rule it broke).
                stamped = await _without_rule_violations(
                    llm,
                    report,
                    stamped,
                    problems,
                    unit=unit,
                    settings=settings,
                    grounding=grounding,
                    support=support,
                )
                unsupported = {}
            if unsupported:
                # Still not supported after the rewrites: what no claim backs is taken out, never
                # kept. The rest of the section is untouched and has already passed every check.
                stamped = _without_unsupported(
                    stamped,
                    unsupported,
                    words_per_minute=settings.SCRIPT_WORDS_PER_MINUTE,
                    topic=unit.title,
                    support=support,
                    restate_from=unit.claims,
                )
                # A section whose only remaining passages move the lesson along ("Today, we will
                # learn about resistance") is as empty as none: such a passage can share a word with
                # a claim, so it passes _is_hollow, but with the sentences that said something
                # taken out the topic would be named in the lesson and never explained.
                only_signposts = all(is_signpost_only(s.narration_text) for s in stamped)
                if not stamped or only_signposts or _is_hollow(stamped, unit.claims):
                    raise HollowSectionError(
                        f"Nothing the writer produced for the topic '{unit.topic.title}' was "
                        "supported by its verified claims. Generate the script again."
                    )
                remaining = _invalid_segments(stamped, unit, settings=settings, grounding=grounding)
                if remaining:
                    raise remaining[0][1]
        except (HollowSectionError, UngroundedSegmentError, UnsourcedSegmentError) as exc:
            if not settings.SCRIPT_FALLBACK_TO_CLAIMS:
                raise
            # The writer could not produce wording these claims support, even after rewrites and
            # removals. The topic is not dropped and nothing unsupported is kept: its verified
            # claims are read out as they stand (each one is backed by a cited passage), and the
            # job's result says so.
            stamped = _claims_as_section(unit, settings)
            if support is not None:
                support.fallback_sections.append(
                    {"topic": unit.topic.title, "claims": len(stamped), "reason": str(exc)}
                )
            log.warning("scripts.section_fell_back_to_claims", topic=unit.topic.title)
        fell_back = support is not None and any(
            entry["topic"] == unit.topic.title for entry in support.fallback_sections
        )
        if not fell_back:
            # An illustrative "like tigers" no claim names is not kept (a fallback section reads
            # the claims out as they stand and has none).
            stamped = _without_unnamed_examples(
                stamped,
                unit.claims,
                words_per_minute=settings.SCRIPT_WORDS_PER_MINUTE,
                topic=unit.title,
                support=support,
            )
        all_segments.extend(stamped)
        if unit.grouped and unit.unit_index == unit.unit_count - 1:
            # Every topic a shared section covers must be explained in it, not only named. One the
            # writer left out is given a passage that reads its own first verified claim out as it
            # stands - grounded by construction - and the job's result says so.
            for member, claim in _uncovered_members(unit, all_segments[section_start:]):
                all_segments.append(_repair_segment(member, claim, settings))
                if repairs is not None:
                    repairs.append({"topic": member.title, "claim": claim.text})
                log.info("scripts.grouped_topic_repaired", topic=member.title)
        if unit.unit_index == unit.unit_count - 1:
            previous_topic_title = unit.title
        previous_tail = _tail(stamped[-1].narration_text, settings.CONTINUITY_CONTEXT_CHARS)

    return all_segments


def _unit_summary(unit: _SectionUnit) -> str | None:
    if not unit.grouped:
        return unit.topic.summary
    parts = [f"{member.title}: {member.summary}" for member, _ in unit.members if member.summary]
    return " ".join(parts) or None


def _unit_keywords(unit: _SectionUnit) -> tuple[str, ...]:
    """The writer's keywords. For a grouped section every topic's title comes first, so the
    writer is told to cover each of them."""
    if not unit.grouped:
        return tuple(unit.topic.keywords)
    keywords: dict[str, None] = {}
    for member, _ in unit.members:
        keywords.setdefault(member.title, None)
    for member, _ in unit.members:
        for keyword in member.keywords:
            keywords.setdefault(keyword, None)
    return tuple(keywords)


async def _generate_and_attach(
    session: AsyncSession,
    llm: LLM,
    *,
    project_id: UUID,
    script_id: UUID,
    job_id: UUID,
    payload: dict[str, Any],
    sessionmaker: async_sessionmaker[AsyncSession] | None,
    report: UsageReport,
    similarity: TextSimilarity,
) -> dict[str, object]:
    settings = get_settings()

    project = await projects_repo.get_by_id(session, project_id)
    if project is None:
        raise NotFoundError(f"Project {project_id} not found.")

    topic_ids = _parse_topic_ids(payload)
    all_topics = await project_topics_repo.list_all_by_project(session, project_id)
    topics_by_id = {topic.id: topic for topic in all_topics}
    topics = [topics_by_id[topic_id] for topic_id in topic_ids if topic_id in topics_by_id]
    if not topics:
        raise JobError("None of this generation's accepted topics could be found any more.")

    await _report_progress(
        sessionmaker, job_id=job_id, base_payload=payload, stage="preparing_outline"
    )

    claims_by_topic: dict[UUID, list[ClaimVerificationRecord]] = {}
    claims_left_out_unbacked = 0
    general_knowledge = await general_knowledge_service.applies_to(session, project)
    for topic in topics:
        supported = await claim_verifications_repo.list_supported_by_topic(
            session,
            project_id=project_id,
            topic_id=topic.id,
            include_general_knowledge=general_knowledge,
        )
        backed = await claim_backing_service.keep_backed_claims(
            session, project_id=project_id, claims=supported
        )
        supported = backed.claims
        claims_left_out_unbacked += len(backed.left_out)
        # Defence in depth: enqueue-time already required every one of these
        # topics to have supported evidence; claims are append-only, so this
        # should never actually be empty by the time the job runs.
        if not supported:
            raise ValidationError(
                f"Topic '{topic.title}' has no verified evidence; generate again once it does."
            )
        claims_by_topic[topic.id] = supported

    # Every topic in the lesson gets enough narration for a real explanation; when the accepted
    # topics cannot all have it within the target, the lesson explains those that fit and reports
    # the rest as omitted - never squeezed in, never dropped silently (domain.topic_selection).
    no_evidence_ids = [
        topic_id
        for topic_id in _parse_uuid_list(payload.get("no_evidence_topic_ids"))
        if topic_id in topics_by_id
    ]
    accepted_count = len(topics) + len(no_evidence_ids)
    ceiling_ms = settings.MAX_RENDER_DURATION_MS * (100 - SCRIPT_CEILING_HEADROOM_PERCENT) // 100
    # A script never holds more than MAX_SCRIPT_WORDS words (domain.script_words). The cut at the
    # end (first MAX_SCRIPT_WORDS words, in order) is the guarantee, but the lesson is *planned* in
    # the budget (domain.script_budget): when the limit is shorter than the project's target, the
    # lesson is planned for the length the limit allows, with the opening and the closing reserved
    # first, so the writer is asked for words that will be kept and the closing is not the first
    # thing lost.
    #
    # That limit belongs to Keywords Mode only (owner, 2026-11-12): ``word_limit`` is ``None`` for a
    # PDF project, which is then planned for its own target length, never cut or refused for its
    # word count, and bounded by its page / size limits and the claim checks alone.
    word_limit = script_word_limit.limit_for_project(project.source_type)
    words_per_minute = settings.SCRIPT_WORDS_PER_MINUTE
    word_limited = word_limit is not None and is_word_limited(
        project.target_duration_ms, word_limit, words_per_minute
    )
    if word_limit is not None:
        planned_target_ms = budget_planned_target_ms(
            project.target_duration_ms, word_limit, words_per_minute
        )
        plan_tolerance = planning_tolerance(
            project.target_duration_ms,
            word_limit,
            words_per_minute,
            settings.SCRIPT_DURATION_TOLERANCE,
        )
    else:
        planned_target_ms = project.target_duration_ms
        plan_tolerance = settings.SCRIPT_DURATION_TOLERANCE
    word_budget = (
        plan_word_budget(
            limit=word_limit,
            opening_words=ms_to_words(
                SELECTION_OVERHEAD_MS * (2 if general_knowledge else 1), words_per_minute
            ),
            closing_words=(
                count_words(closing_text([topic.title for topic in topics]))
                if settings.SCRIPT_FIXED_CLOSING
                else 0
            ),
        )
        if word_limit is not None
        else None
    )
    reserved_words = word_budget.reserved_words if word_budget is not None else 0
    selection = None
    pace = 100
    if settings.TOPIC_SELECTION_ENABLED:
        overhead_ms = SELECTION_OVERHEAD_MS * (2 if general_knowledge else 1)
        if word_limited:
            # The opening and the closing cost what they really have in words.
            overhead_ms = max(overhead_ms, words_to_ms(reserved_words, words_per_minute))
        # Technical wording is spoken more slowly than its word count suggests; the claims predict
        # by how much, so the topics kept also fit the ceiling at the cautious pace it is checked.
        pace = pace_percent(
            [claim.claim_text for claims in claims_by_topic.values() for claim in claims],
            words_per_minute=settings.SCRIPT_WORDS_PER_MINUTE,
            voice_pace_percent=_narrating_voice_pace(project.language, settings),
        )
        selection = select_topics(
            [
                TopicCandidate(
                    topic_id=topic.id,
                    title=topic.title,
                    user_typed=topic.origin == "user",
                    claim_count=len(claims_by_topic[topic.id]),
                    depth=topic.depth,
                    # A topic whose claims take less than the minimum to say is not given time
                    # nothing could fill (domain.topic_selection).
                    evidence_ms=sum(
                        round(
                            len(claim.claim_text.split())
                            / settings.SCRIPT_WORDS_PER_MINUTE
                            * 60_000
                        )
                        for claim in claims_by_topic[topic.id]
                    ),
                )
                for topic in topics
            ],
            # The same budget the fitting below accepts (target plus tolerance), so selection
            # never omits a topic that fitting would have kept.
            target_ms=selection_budget_ms(planned_target_ms, plan_tolerance),
            min_topic_ms=settings.MIN_TOPIC_EXPLANATION_MS,
            overhead_ms=overhead_ms,
            max_topics=settings.MAX_SCRIPT_SECTIONS,
            ceiling_ms=ceiling_ms,
            pace_percent=pace,
        )
        kept = set(selection.selected)
        topics = [topic for topic in topics if topic.id in kept]
        claims_by_topic = {t: c for t, c in claims_by_topic.items() if t in kept}
        if selection.omitted:
            log.info(
                "scripts.topics_selected",
                selected=len(selection.selected),
                omitted=len(selection.omitted),
            )

    # Neighbouring topics often hold the same fact (their claims come from the same passages): say
    # each once, under the topic it fits best, or the lesson repeats itself (domain.claim_dedupe).
    # Overlapping topics ("Solar Power", "How Solar Panels Work") also hold a claim that another
    # claim already tells in full; the embeddings confirm it (domain.repetition).
    claim_texts_all = [claim.claim_text for claims in claims_by_topic.values() for claim in claims]
    await similarity.prime(itertools.combinations(dict.fromkeys(claim_texts_all), 2))

    def _restated(a: ClaimRef, b: ClaimRef) -> bool:
        return tells(a.text, b.text, similarity.score(a.text, b.text))

    deduped = dedupe_claims_across_topics(
        [
            TopicClaims(
                topic.id,
                topic.title,
                [ClaimRef(claim.id, claim.claim_text) for claim in claims_by_topic[topic.id]],
                keywords=tuple(topic.keywords),
                summary=topic.summary or "",
            )
            for topic in topics
        ],
        lesson_title=project.title,
        restated=_restated,
    )
    # A fact is written under the topic it fits best, which may not be the topic it was extracted
    # for (in a short source every topic is extracted from the same passages).
    record_by_id: dict[Hashable, ClaimVerificationRecord] = {
        claim.id: claim for claims in claims_by_topic.values() for claim in claims
    }
    claims_before = sum(len(claims) for claims in claims_by_topic.values())
    extracted_by_topic = {topic_id: list(claims) for topic_id, claims in claims_by_topic.items()}
    for topic in topics:
        claims_by_topic[topic.id] = [record_by_id[claim.id] for claim in deduped[topic.id]]
    claims_deduplicated = claims_before - sum(len(claims) for claims in claims_by_topic.values())

    # One section per topic at the standard floor when the target has the time for it, concise
    # below it, and sections shared by consecutive topics beyond that (domain.section_plan).
    # The opening and the closing are not topics' sections: when the word limit bounds the lesson
    # their words are taken off before the body is shared out (domain.script_budget).
    section_target_ms = (
        max(
            settings.ABSOLUTE_MIN_SECTION_DURATION_MS,
            planned_target_ms - words_to_ms(reserved_words, words_per_minute),
        )
        if word_limited
        else planned_target_ms
    )
    plan = plan_sections(
        [topic.id for topic in topics],
        claim_counts={topic_id: len(claims) for topic_id, claims in claims_by_topic.items()},
        target_duration_ms=section_target_ms,
        standard_floor_ms=settings.MIN_SECTION_DURATION_MS,
        absolute_floor_ms=settings.ABSOLUTE_MIN_SECTION_DURATION_MS,
        max_sections=settings.MAX_SCRIPT_SECTIONS,
        topic_floor_ms=TOPIC_FLOOR_MS,
    )
    topics_by_id_planned = {topic.id: topic for topic in topics}
    units = _build_units(plan, topics_by_id_planned, claims_by_topic, settings)
    section_of_topic = {
        topic_id: section for section in plan.sections for topic_id in section.topic_ids
    }

    call_budget = max_provider_calls(
        max_target_duration_ms=MAX_TARGET_DURATION_MS,
        max_section_duration_ms=settings.MAX_SECTION_DURATION_MS,
        max_script_sections=settings.MAX_SCRIPT_SECTIONS,
    )
    if 1 + 2 * len(units) > call_budget:
        # Enforced, not merely documented (domain.script_duration.max_provider_calls):
        # this should never trip given enqueue's own MAX_SCRIPT_SECTIONS / duration
        # checks, but a generation is refused rather than left to run unbounded.
        raise JobError(
            "This generation would need more provider calls than are allowed; reduce "
            "the number of accepted topics or the target duration."
        )

    audience, tone = instructions_service.audience_and_tone(project)
    brief = ScriptBrief(
        topic=project.title,
        language=project.language,
        audience=audience,
        tone=tone,
        instructions=instructions_service.prompt_block(project),
        general_knowledge=general_knowledge,
    )
    outline_topics = [
        OutlineTopicBrief(
            topic_id=unit.topic.id,
            title=unit.title,
            summary=_unit_summary(unit),
            keywords=_unit_keywords(unit),
            duration_ms=section_of_topic[unit.topic.id].duration_ms,
        )
        for unit in units
        if unit.unit_index == 0
    ]
    outline_draft = await record_call(
        report, "script_outline", llm.compose_script_outline(brief, outline_topics)
    )
    outline_by_topic = {topic.topic_id: topic for topic in outline_draft.topics}

    # What the wording may draw on: for each topic, its title and every claim the writer was shown
    # for it; for the lesson as a whole, the project's and the topics' own titles.
    grounding = GroundingReference(
        topic_texts={
            unit.topic.id: " ".join([unit.topic.title, *(claim.text for claim in unit.claims)])
            for unit in units
        },
        frame_text=" ".join([project.title, *(topic.title for topic in topics)]),
    )
    retried: list[dict[str, object]] = []
    repaired: list[dict[str, object]] = []
    judge_model = settings.SUPPORT_CHECK_LLM_MODEL.strip()
    support = SupportLog(
        enabled=settings.SCRIPT_SUPPORT_CHECK_ENABLED,
        judge=(
            llm_from_settings(settings, model=judge_model)
            if judge_model and judge_model != llm.model
            else None
        ),
    )

    segments = await _generate_units(
        llm,
        brief,
        outline_draft.title,
        units,
        outline_by_topic,
        settings,
        sessionmaker=sessionmaker,
        job_id=job_id,
        payload=payload,
        report=report,
        kind="script_section",
        grounding=grounding,
        retries=retried,
        support=support,
        repairs=repaired,
    )

    estimated_total = sum(segment.estimated_duration_ms for segment in segments)
    first_pass_estimated_ms = estimated_total
    correction_applied = False
    correction_failed: str | None = None
    # A script that is short because the checks took unsupported text out of it, and that already
    # draws on most of the claims it was given, is short because those claims cannot carry more: a
    # second pass would ask for more words from the same claims. While many claims are still unused
    # the writer simply covered too few, and a second pass (asking it to cover more) is worth it.
    claims_given = {claim.id for unit in units for claim in unit.claims}

    def _evidence_limited(cited: set[str]) -> bool:
        coverage = len(cited & claims_given) / len(claims_given) if claims_given else 1.0
        return (
            support.enabled
            and bool(support.removed or support.rewrites_for_support or support.fallback_sections)
            and coverage >= EVIDENCE_COVERAGE_FLOOR
        )

    evidence_limited = _evidence_limited(
        {claim_id for segment in segments for claim_id in segment.claim_ids}
    )
    length = decide_length_correction(
        estimated_total,
        planned_target_ms,
        settings.SCRIPT_DURATION_TOLERANCE,
        evidence_limited=evidence_limited,
    )
    if settings.MAX_SCRIPT_CORRECTION_ATTEMPTS >= 1 and length == "rescale":
        await _report_progress(
            sessionmaker, job_id=job_id, base_payload=payload, stage="correcting_duration"
        )
        factor = planned_target_ms / estimated_total
        rescaled_units = [
            replace(unit, duration_ms=max(1, round(unit.duration_ms * factor))) for unit in units
        ]
        corrected_retries: list[dict[str, object]] = []
        corrected_repairs: list[dict[str, object]] = []
        try:
            corrected = await _generate_units(
                llm,
                brief,
                outline_draft.title,
                rescaled_units,
                outline_by_topic,
                settings,
                sessionmaker=sessionmaker,
                job_id=job_id,
                payload=payload,
                report=report,
                kind="script_correction",
                grounding=grounding,
                retries=corrected_retries,
                support=support,
                repairs=corrected_repairs,
            )
        except (UnsourcedSegmentError, UngroundedSegmentError, HollowSectionError) as exc:
            # The correction pass only tunes the length; the first draft already passed every
            # section check. A rewrite that cannot satisfy those same checks is not accepted - and
            # it must not cost the valid draft either: the first draft is kept, unchanged, and the
            # reason is recorded. Nothing is relaxed: only checked text is ever used.
            correction_failed = str(exc)
            log.warning("scripts.correction_pass_failed", reason=correction_failed)
        else:
            segments = corrected
            # Only the pass that is kept describes the script that is kept.
            retried = corrected_retries
            repaired = corrected_repairs
            estimated_total = sum(segment.estimated_duration_ms for segment in segments)
            correction_applied = True
        # Duration is a target, not a hard gate (rule: TTS does not exist yet,
        # so this is a WPM estimate): the result is accepted from here on
        # regardless of whether it is still outside tolerance.

    # A lesson begins by saying what it is about. The writer's introduction is usually an overview
    # no single claim states, which the support check removes, so a script that does not begin by
    # naming its subject gets a fixed opening (domain.script_opening), added below.
    subject = _lesson_subject(topics, topics_by_id)
    opening_needed = settings.SCRIPT_FIXED_OPENING and not (
        segments and has_opening(segments[0].narration_text, subject)
    )
    # The writer opens most sections with "Today, we will learn about ..."; the lesson keeps its
    # first announcement and loses the repeats, and any "Today, we have learned ..." before the
    # closing. With the fixed opening, that is the first announcement.
    segments, openers_removed = drop_repeated_openers(
        segments, words_per_minute=settings.SCRIPT_WORDS_PER_MINUTE, announced=opening_needed
    )
    # A sentence that says nothing an earlier one has not is left out (domain.repetition).
    sentences = [s for segment in segments for s in split_sentences(segment.narration_text)]
    await similarity.prime(itertools.combinations(dict.fromkeys(sentences), 2))
    claim_text_of = {
        str(claim.id): (claim.id, claim.claim_text)
        for claims in extracted_by_topic.values()
        for claim in claims
    }

    def _still_stands(segment: ScriptSegmentDraft) -> bool:
        """Whether what is left of a passage still passes the citation rule
        (``domain.script_provenance.filter_and_validate``)."""
        if segment.connective or is_signpost_only(segment.narration_text):
            return True
        cited = [claim_text_of[c] for c in segment.claim_ids if c in claim_text_of]
        return bool(relevant_claim_ids(segment.narration_text, [c for c, _ in cited], dict(cited)))

    segments, repeats = drop_repeated_explanations(
        segments,
        stands=_still_stands,
        split=split_sentences,
        exempt=is_recap_or_signpost,
        similarity=similarity.score,
        words_per_minute=settings.SCRIPT_WORDS_PER_MINUTE,
    )
    if repeats:
        log.warning(
            "scripts.repeated_explanations",
            removed=sum(r.removed for r in repeats),
            kept=sum(not r.removed for r in repeats),
        )
    # Every selected topic was planned at MIN_TOPIC_EXPLANATION_MS; the support check may since have
    # taken it under that. It is given back its own unnarrated verified claims, read out as they
    # stand, up to the minimum - never padded (domain.topic_floor).
    floor_top_ups: list[dict[str, object]] = []
    if settings.TOPIC_SELECTION_ENABLED and settings.SCRIPT_TOP_UP_TO_FLOOR:
        narrated_text = [s for segment in segments for s in split_sentences(segment.narration_text)]
        await similarity.prime(
            (claim_text, sentence)
            for claim_text in dict.fromkeys(claim_texts_all)
            for sentence in narrated_text
        )
        segments, floor_top_ups = _topped_up_to_floor(
            segments,
            units,
            settings,
            {topic_id: _as_claims(claims) for topic_id, claims in extracted_by_topic.items()},
            similarity=similarity.score,
        )
    estimated_total = sum(segment.estimated_duration_ms for segment in segments)

    await _report_progress(
        sessionmaker, job_id=job_id, base_payload=payload, stage="validating_provenance"
    )

    opening_position: int | None = None
    if opening_needed:
        segments = [_opening_segment(subject, settings), *segments]
        opening_position = 0
    if general_knowledge:
        # A lesson that rests on general knowledge says so aloud before anything else. The
        # sentence is fixed text (``domain.general_knowledge``), never written by the model.
        segments = [_general_knowledge_notice(topics[0].id, settings), *segments]
        opening_position = None if opening_position is None else 1
    fixed_opening = None if opening_position is None else segments[opening_position]
    # A lesson ends. The writer's own closing is often a synthesis no single claim states, which the
    # support check rightly removes, so a script that does not end in one gets a fixed closing that
    # names the topics it covered and asserts nothing else (domain.script_closing).
    closing_added = settings.SCRIPT_FIXED_CLOSING and not (
        segments and has_closing(segments[-1].narration_text)
    )
    if closing_added:
        segments = [*segments, _closing_segment(topics, settings)]
    # The script as written and checked, before any length fitting removes a passage: what the
    # report compares the saved script with.
    words_written = count_script_words([segment.narration_text for segment in segments])

    # Never a script the renderer would have to refuse: one estimated over the longest video that
    # can be made (less a headroom for pauses and rounding) is shortened here, by whole passages,
    # never taking a topic's last explanation or its definition (domain.script_ceiling). Then, the
    # same way, a script well over its *target* is brought back to it: the writer does not count
    # words, and a section is longer than the planned floor (2026-10-28: 172 s for a 2-minute,
    # 15-topic lesson). Depth is left out, never a topic.
    topic_of_claim = {
        str(claim.id): topic_id for topic_id, claims in claims_by_topic.items() for claim in claims
    }
    definition_of_claim = {
        str(claim.id): topic_id
        for topic_id, claims in claims_by_topic.items()
        for claim in claims
        if is_definition(claim.claim_text)
    }

    def _time_shares(segment: ScriptSegmentDraft) -> tuple[tuple[Hashable, float], ...]:
        """How the passage's time counts for each topic, as the coverage report counts it: by the
        claims it cites, or wholly for the topic it is filed under when it cites none."""
        owners = [topic_of_claim[c] for c in segment.claim_ids if c in topic_of_claim]
        if not owners:
            return ((segment.topic_id, 1.0),) if segment.topic_id is not None else ()
        counts: dict[Hashable, int] = {}
        for owner in owners:
            counts[owner] = counts.get(owner, 0) + 1
        return tuple((owner, count / len(owners)) for owner, count in counts.items())

    # The voice that will narrate this script: a slower one than the calibration voice gets a
    # proportionally longer estimate (domain.tts_voice.voice_pace_percent).
    voice_pace = _narrating_voice_pace(project.language, settings)

    def _cautious_ms(segment: ScriptSegmentDraft) -> int:
        """The longer of the words-per-minute estimate and the character-based one: each runs
        short for some text (technical names; very short words)."""
        return max(
            segment.estimated_duration_ms,
            spoken_ms_upper_bound(
                segment.narration_text,
                sentence_pause_ms=settings.PIPER_SENTENCE_PAUSE_MS,
                end_pause_ms=settings.PIPER_SEGMENT_END_PAUSE_MS,
                voice_pace_percent=voice_pace,
            ),
        )

    def _quick_ms(segment: ScriptSegmentDraft) -> int:
        """What a passage counts towards its topic's minimum: the quick estimate, so a topic kept
        at the minimum really has it once narrated."""
        return spoken_ms_lower_bound(
            segment.narration_text,
            sentence_pause_ms=settings.PIPER_SENTENCE_PAUSE_MS,
            end_pause_ms=settings.PIPER_SEGMENT_END_PAUSE_MS,
        )

    def _trimmed(
        current: list[ScriptSegmentDraft],
        limit_ms: int,
        event: str,
        *,
        topic_floor_ms: int = 0,
        relax_above_ms: int | None = None,
        cautious: bool = False,
        by_words: bool = False,
    ) -> tuple[list[ScriptSegmentDraft], list[dict[str, object]], bool]:
        """Whole passages out until the total is within ``limit_ms``. With ``by_words`` the unit is
        words, not milliseconds: ``limit_ms``, ``topic_floor_ms`` and ``relax_above_ms`` are then
        word counts (the word budget, domain.script_budget)."""
        trim = trim_to_ceiling(
            [
                PassageCost(
                    section=(
                        section_of_topic[segment.topic_id].primary
                        if segment.topic_id in section_of_topic
                        else segment.topic_id
                    ),
                    duration_ms=count_words(segment.narration_text)
                    if by_words
                    else _cautious_ms(segment)
                    if cautious
                    else segment.estimated_duration_ms,
                    explains=frozenset(
                        topic_of_claim[claim_id]
                        for claim_id in segment.claim_ids
                        if claim_id in topic_of_claim
                    ),
                    defines=frozenset(
                        definition_of_claim[claim_id]
                        for claim_id in segment.claim_ids
                        if claim_id in definition_of_claim
                    ),
                    # The spoken general-knowledge notice and the fixed opening are never cut.
                    removable=not (general_knowledge and position == 0)
                    and segment is not fixed_opening,
                    time_shares=_time_shares(segment),
                    floor_duration_ms=_quick_ms(segment) if cautious and not by_words else None,
                )
                for position, segment in enumerate(current)
            ],
            limit_ms,
            topic_floor_ms=topic_floor_ms,
            relax_above_ms=relax_above_ms,
        )
        removed: list[dict[str, object]] = []
        for index in trim.removed:
            topic_id = current[index].topic_id
            removed.append(
                {
                    "topic": topics_by_id_planned[topic_id].title
                    if topic_id is not None and topic_id in topics_by_id_planned
                    else None,
                    "passage": current[index].narration_text,
                    "duration_ms": current[index].estimated_duration_ms,
                }
            )
        if trim.removed:
            log.warning(
                event, removed=len(trim.removed), within=trim.within_ceiling, ms=trim.total_ms
            )
        return [current[index] for index in trim.kept], removed, trim.floor_relaxed

    ceiling_trims: list[dict[str, object]] = []
    estimated_total = sum(segment.estimated_duration_ms for segment in segments)
    # The ceiling is checked against a cautious, character-based estimate of the narration with its
    # pauses (domain.script_ceiling.spoken_ms_upper_bound): a words-per-minute estimate runs short
    # for technical text, and a script over the ceiling is only discovered at render otherwise.
    # With topic selection, every kept topic keeps MIN_TOPIC_EXPLANATION_MS of that cautious time
    # for as long as the ceiling allows (the selection made room for it).
    cautious_total = sum(_cautious_ms(segment) for segment in segments)
    ceiling_floor_relaxed = False
    if cautious_total > ceiling_ms:
        segments, ceiling_trims, ceiling_floor_relaxed = _trimmed(
            segments,
            ceiling_ms,
            "scripts.trimmed_to_ceiling",
            topic_floor_ms=settings.MIN_TOPIC_EXPLANATION_MS
            if settings.TOPIC_SELECTION_ENABLED
            else 0,
            cautious=True,
        )
        estimated_total = sum(segment.estimated_duration_ms for segment in segments)
        cautious_total = sum(_cautious_ms(segment) for segment in segments)

    target_ms = planned_target_ms
    fit_limit_ms = round(target_ms * (1 + plan_tolerance))
    before_fit_ms = estimated_total
    target_trims: list[dict[str, object]] = []
    fitted_within = estimated_total <= fit_limit_ms
    topic_floor_ms = (
        settings.MIN_TOPIC_EXPLANATION_MS if settings.TOPIC_SELECTION_ENABLED else TOPIC_FLOOR_MS
    )
    floor_relaxed = False
    if settings.SCRIPT_FIT_TO_TARGET and not fitted_within:
        # Trimmed towards the target itself, whole passages only, keeping every topic's share at
        # or above the floor; below it only if the script would otherwise stay over the tolerance.
        segments, target_trims, floor_relaxed = _trimmed(
            segments,
            min(target_ms, ceiling_ms),
            "scripts.fitted_to_target",
            topic_floor_ms=topic_floor_ms,
            relax_above_ms=min(fit_limit_ms, ceiling_ms),
        )
        estimated_total = sum(segment.estimated_duration_ms for segment in segments)
        fitted_within = estimated_total <= fit_limit_ms

    # The word budget (domain.script_budget): a script still over the limit is brought within it by
    # whole passages, by the same rules as the other fitting - never a topic's last explanation or
    # its definition, and never the closing (the last passage). Counted in words, the unit the
    # limit is in, so nothing depends on a pace estimate.
    words_before_budget = count_script_words([segment.narration_text for segment in segments])
    topics_before_budget = topic_order([segment.topic_id for segment in segments])
    budget_trims: list[dict[str, object]] = []
    budget_floor_relaxed = False
    if word_limit is not None and words_before_budget > word_limit:
        segments, budget_trims, budget_floor_relaxed = _trimmed(
            segments,
            word_limit,
            "scripts.trimmed_to_word_budget",
            topic_floor_ms=ms_to_words(
                settings.MIN_TOPIC_EXPLANATION_MS
                if settings.TOPIC_SELECTION_ENABLED
                else TOPIC_FLOOR_MS,
                words_per_minute,
            ),
            relax_above_ms=word_limit,
            by_words=True,
        )
    words_after_budget = count_script_words([segment.narration_text for segment in segments])

    # The hard word limit, last: whatever the writer wrote and the fitting kept, the script that is
    # saved is its first MAX_SCRIPT_WORDS words and nothing after them (domain.script_words). The
    # count is made again from the stored text, and a script still over it is never saved. After the
    # budget trim above this should find nothing to cut; when it does, the report says so.
    segments, word_limit_report = _truncate_to_word_limit(
        segments, limit=word_limit, closing_added=closing_added, settings=settings
    )
    words_final = count_script_words([segment.narration_text for segment in segments])
    topics_cut = topics_without_text(
        topics_before_budget, topic_order([segment.topic_id for segment in segments])
    )
    final_has_closing = bool(segments) and (
        (closing_added and not word_limit_report["closing_removed"])
        or has_closing(segments[-1].narration_text)
    )
    estimated_total = sum(segment.estimated_duration_ms for segment in segments)
    reindexed = [replace(segment, segment_index=index) for index, segment in enumerate(segments)]
    draft = ScriptDraft(
        title=outline_draft.title, segments=reindexed, estimated_duration_ms=estimated_total
    )
    supported_claim_ids, all_claim_texts, grounding = _final_check_inputs(
        units,
        {topic_id: _as_claims(claims) for topic_id, claims in extracted_by_topic.items()},
        reindexed,
        grounding,
    )
    validated = filter_and_validate(
        draft,
        supported_claim_ids,
        settings.SCRIPT_WORDS_PER_MINUTE,
        grounding=grounding,
        claim_texts=all_claim_texts,
    )
    final_words = check_word_limit(
        [segment.narration_text for segment in validated.segments], word_limit
    )
    if word_limit is not None and not final_words.within_limit:
        raise JobError(
            f"The script came to {final_words.word_count} words even after shortening, and the "
            f"limit is {word_limit}. Nothing was saved; generate the script again, or accept "
            "fewer topics."
        )
    weak_citations = []
    for segment in validated.segments:
        coverage = weak_citation_coverage(
            segment.narration_text, segment.claim_verification_ids, all_claim_texts
        )
        if coverage is not None and coverage < WEAK_CITATION_COVERAGE:
            weak_citations.append(
                {"segment_index": segment.segment_index, "coverage": round(coverage, 2)}
            )

    # A heading is not proof of content: every passage is checked against the claims it cites, by
    # the same rule the coverage report uses (domain.topic_alignment). The placement above gives a
    # topic only claims that belong to it, so this should find nothing; if it ever does, the job's
    # result says so instead of the lesson silently teaching one topic under another's heading.
    alignment_names = topic_names(
        {topic.id: topic.title for topic in topics},
        list(all_claim_texts.values()),
        keywords={topic.id: tuple(topic.keywords) for topic in topics},
        summaries={topic.id: topic.summary or "" for topic in topics},
        lesson_title=project.title,
    )
    off_topic = off_topic_segments(
        [
            AlignmentSegment(
                index=segment.segment_index,
                topic_id=segment.topic_id,
                claim_ids=segment.claim_verification_ids,
                section_topic_ids=section_of_topic[segment.topic_id].topic_ids
                if segment.topic_id in section_of_topic
                else (),
            )
            for segment in validated.segments
        ],
        claim_texts=all_claim_texts,
        extracted_for={claim_id: record.topic_id for claim_id, record in record_by_id.items()},
        names=alignment_names,
        lesson_topic_ids=[topic.id for topic in topics],
    )
    title_of_topic: dict[Hashable, str] = {topic.id: topic.title for topic in topics}
    if off_topic:
        log.warning("scripts.off_topic_passages", count=len(off_topic))

    await _report_progress(sessionmaker, job_id=job_id, base_payload=payload, stage="finalising")

    try:
        attached = await scripts_repo.attach_draft(
            session,
            project_id=project_id,
            script_id=script_id,
            draft=validated,
            llm_model=llm.model,
            # Proven again on the stored text, inside the same SAVEPOINT: a script over the limit
            # is never left behind as a draft, and the script it would replace is never
            # superseded.
            max_words=word_limit,
        )
    except ScriptTooLongError as exc:
        raise JobError(
            f"The saved script came to {exc.words} words, and the limit is {exc.limit}. "
            "Nothing was kept; generate the script again."
        ) from exc
    if attached is None:
        raise ConflictError(f"Script {script_id} is no longer pending; cannot attach a draft.")

    target = project.target_duration_ms
    difference = validated.estimated_duration_ms - target
    return {
        "script_id": str(script_id),
        "segment_count": len(validated.segments),
        "topic_count": len(topics),
        "estimated_duration_ms": validated.estimated_duration_ms,
        "target_duration_ms": target,
        "duration_difference_ms": difference,
        "duration_difference_pct": round(difference / target * 100, 1) if target else 0.0,
        "correction_applied": correction_applied,
        # The hard word limit (domain.script_words): the words the saved script holds, counted from
        # its own text, and what was done to stay within the limit. ``word_limited`` says the
        # limit, not the project's target, bounded the lesson's length (the target is left as it
        # was set; ``planned_target_ms`` is the length the lesson was planned for).
        "word_count": final_words.word_count,
        "word_limit": {
            **word_limit_report,
            # What the writer produced, whichever cut removed it: ``words_before`` is the text
            # before the budget trim, ``truncated`` says that any words were removed at all, and
            # ``hard_cut`` that the last-resort first-N-words cut (not whole passages) had to run.
            "words_before": words_written,
            "words_removed": max(0, words_written - words_final),
            "truncated": word_limit is not None
            and (
                (word_limited and words_written > words_final) or words_before_budget > words_final
            ),
            "hard_cut": word_limit_report["truncated"],
            "word_limited": word_limited,
            "planned_target_ms": planned_target_ms,
            # The budget the lesson was planned inside (domain.script_budget), and what happened to
            # the written text before the hard cut: whole passages taken out to fit it, and the
            # words before and after. The hard cut above then normally finds nothing to remove.
            "budget": {
                "limit": word_budget.limit if word_budget is not None else None,
                "opening_words": word_budget.opening_words if word_budget is not None else 0,
                "closing_words": word_budget.closing_words if word_budget is not None else 0,
                "body_words": word_budget.body_words if word_budget is not None else None,
                "words_written": words_written,
                "words_before_budget_trim": words_before_budget,
                "words_after_budget_trim": words_after_budget,
                "passages_trimmed": len(budget_trims),
                "floor_relaxed": budget_floor_relaxed,
            },
            # Facts about the script as saved, not the plan: whether it ends in a closing, and
            # the topics the cuts took out of the lesson entirely (ids and titles).
            "conclusion_present": final_has_closing,
            "topics_cut_ids": [str(topic_id) for topic_id in topics_cut],
            "topics_cut": [
                title_of_topic[topic_id] for topic_id in topics_cut if topic_id in title_of_topic
            ],
        },
        # The first pass's own length, before any correction: what the correction pass gained (or
        # not) is then measurable from the job's history rather than guessed.
        "first_pass_estimated_ms": first_pass_estimated_ms,
        # The longest script that may be narrated (MAX_RENDER_DURATION_MS less a headroom), and any
        # whole passages taken out to stay within it (domain.script_ceiling).
        "ceiling_ms": ceiling_ms,
        "ceiling_trims": ceiling_trims,
        # True when keeping within the ceiling took a topic below MIN_TOPIC_EXPLANATION_MS.
        "ceiling_floor_relaxed": ceiling_floor_relaxed,
        # Passages left out to bring a script well over its target back to it (whole passages,
        # never a topic's last explanation or its definition), and whether that was enough: when
        # every topic is down to its last explanation the script stays longer than asked.
        "target_fit": {
            "target_ms": target_ms,
            "limit_ms": fit_limit_ms,
            "before_ms": before_fit_ms,
            "after_ms": estimated_total,
            "within_tolerance": fitted_within,
            "removed": target_trims,
            # Every topic is kept at or above this estimated share of the narration while
            # fitting; ``floor_relaxed`` says a topic went below it to get within the tolerance.
            "topic_floor_ms": topic_floor_ms,
            "floor_relaxed": floor_relaxed,
        },
        # False only when even one explanation per topic is longer than the ceiling: the renderer
        # will then refuse the video and say so - nothing is dropped to hide it.
        "within_ceiling": validated.estimated_duration_ms <= ceiling_ms
        and cautious_total <= ceiling_ms,
        # The cautious, character-based estimate the ceiling was checked against.
        "cautious_duration_ms": cautious_total,
        # Claims left out because another topic holds the same fact (said once, where it fits).
        "claims_deduplicated": claims_deduplicated,
        # Supported claims not used because the passages they cite do not hold their wording and no
        # other passage of the source states them (services.claim_backing).
        "claims_left_out_unbacked": claims_left_out_unbacked,
        # Announcements ("Today, we will learn ...") taken out after the first one.
        "repeated_openers_removed": openers_removed,
        # Whether the script was given its fixed opening because it did not begin by naming its
        # subject.
        "opening_added": opening_needed,
        # Sentences that told an explanation a second time: taken out, or kept because they were
        # all a topic had left. ``available`` is False when the embeddings could not be had, so
        # only near-identical wording was recognised.
        "repeated_explanations": {
            "available": similarity.available,
            "removed": [
                {"sentence": r.sentence, "earlier": r.earlier} for r in repeats if r.removed
            ],
            "kept": [
                {"sentence": r.sentence, "earlier": r.earlier} for r in repeats if not r.removed
            ],
        },
        # Topics the checks left under MIN_TOPIC_EXPLANATION_MS (cautious estimate), what each was
        # given back from its own unnarrated verified claims, and whether that reached the minimum.
        "floor_top_ups": floor_top_ups,
        # Whether the script was given its fixed closing because it did not end in one.
        "closing_added": closing_added,
        # Whether this script covers more topics than its target has standard-depth time for:
        # ``True`` means the per-section floor was dropped from ``MIN_SECTION_DURATION_MS`` to
        # the largest value that still fits every topic in the target (down to
        # ``ABSOLUTE_MIN_SECTION_DURATION_MS``). The UI reads this flag to tell the reader the
        # lesson covers all accepted topics but at less depth than usual.
        # Judged on the script as saved, not on the plan: true when the plan was concise, or when a
        # topic ended with less narration than a standard-depth section (the word budget makes
        # that the usual case), or when a topic lost all of its narration to the cuts.
        # ``planned_concise_coverage`` is what the plan alone said.
        "concise_coverage": plan.concise
        or bool(topics_cut)
        or _any_topic_below(validated.segments, topics, settings.MIN_SECTION_DURATION_MS),
        "planned_concise_coverage": plan.concise,
        "section_floor_ms": plan.floor_ms,
        # Whether some sections cover several consecutive topics (more topics than sections of the
        # absolute floor fit in the target, or than MAX_SCRIPT_SECTIONS), and how many sections.
        "grouped_sections": plan.grouped,
        "section_count": len(plan.sections),
        # Whether every planned section has at least TOPIC_FLOOR_MS for each topic it covers (false
        # only when even that much per topic cannot fit the target).
        "planned_topic_floor_met": plan.topic_floor_met,
        # Which accepted topics the lesson explains and which were omitted because they could not
        # each have MIN_TOPIC_EXPLANATION_MS within the target - reported, never silent.
        "topic_selection": (
            {
                "accepted": accepted_count,
                "selected": len(selection.selected),
                "omitted_topic_ids": [str(t) for t in selection.omitted],
                "omitted": [topics_by_id[t].title for t in selection.omitted],
                # Accepted, but nothing verified supports them: not taught (enqueue left them out).
                "no_evidence_topic_ids": [str(t) for t in no_evidence_ids],
                "no_evidence": [topics_by_id[t].title for t in no_evidence_ids],
                "min_topic_ms": settings.MIN_TOPIC_EXPLANATION_MS,
                # The length selection planned against (target plus fitting tolerance).
                "budget_ms": selection_budget_ms(planned_target_ms, plan_tolerance),
                # True when the word limit, not the target, is what the selection planned against
                # (domain.script_budget): the omissions are then "left out to fit the word limit".
                "word_limited": word_limited,
                "capacity": selection.capacity,
                # How much slower than its words the claims' wording is expected to be spoken.
                "pace_percent": pace,
                "needed_for_all_ms": selection.needed_for_all_ms,
            }
            if selection is not None
            else None
        ),
        # The topics of every section that covers more than one, first topic first (its passages
        # are filed under it): what the coverage report checks a shared section's passages against.
        "sections": [
            [str(topic_id) for topic_id in section.topic_ids]
            for section in plan.sections
            if len(section.topic_ids) > 1
        ],
        # The claims each topic was given, after de-duplication - what the coverage report
        # (domain.topic_coverage) measures every topic's narration against.
        "topic_claims": {
            str(topic_id): [str(claim.id) for claim in claims]
            for topic_id, claims in claims_by_topic.items()
        },
        # Topics of a shared section the writer left out, each given a passage reading one of its
        # own verified claims out as it stands.
        "coverage_repairs": repaired,
        # Why the script is shorter than the target, when it is: ``"evidence_limited"`` means the
        # checks removed or rewrote unsupported text and the final script already draws on most of
        # its claims, so the verified claims cannot honestly carry more - nothing was added to reach
        # the target; ``"writer_short"`` means claims were left unused, so a new version may be
        # longer. ``None`` when the length is as asked.
        "shortfall_reason": _shortfall_reason(
            short=validated.estimated_duration_ms
            < planned_target_ms * (1 - settings.SCRIPT_DURATION_TOLERANCE),
            evidence_limited=_evidence_limited(
                {
                    str(claim_id)
                    for segment in validated.segments
                    for claim_id in segment.claim_verification_ids
                }
            ),
        ),
        # Why the optional length-correction pass was dropped and the first draft kept, if it was.
        "correction_failed": correction_failed,
        # Sections whose first draft broke a script rule and were rewritten once, with what was
        # wrong; a rewrite that still broke a rule would have failed the generation.
        "section_retries": retried,
        # Cited segments whose cited claims cover little of their wording: for the reviewer's
        # second look, never a rejection (an analogy legitimately adds words).
        "weak_citation_segments": weak_citations,
        # Passages filed under one topic whose cited claims all belong to others (should be none).
        "off_topic_passages": [
            {
                "segment_index": found.index,
                "topic": title_of_topic.get(found.topic_id),
                "explains": [
                    title_of_topic[t] for t in found.cited_topic_ids if t in title_of_topic
                ],
            }
            for found in off_topic
        ],
        # True when the lesson rests on the model's general knowledge (a keyword-only project): its
        # claims were never checked against a document, and the script opens by saying so.
        "general_knowledge": general_knowledge,
        # The sentence-level support check (``domain.narration_support``): how many sentences were
        # judged against the verified claims, which were taken out and why, and how many could not
        # be judged. ``None`` when the check is switched off.
        "support_check": support.as_dict(),
        "input_tokens": report.total.input_tokens or 0,
        "output_tokens": report.total.output_tokens or 0,
        "usage": report.as_dict(),
        "llm_model": llm.model,
    }


async def _mark_job_succeeded(
    session: AsyncSession, *, job_id: UUID, result: dict[str, object]
) -> JobRecord:
    updated = await jobs_repo.update(
        session,
        job_id=job_id,
        status="succeeded",
        finished_at=datetime.now(UTC),
        result=result,
    )
    assert updated is not None
    return updated


async def _mark_job_failed(
    session: AsyncSession, *, job_id: UUID, error: str, result: dict[str, object] | None = None
) -> JobRecord:
    updated = await jobs_repo.update(
        session,
        job_id=job_id,
        status="failed",
        finished_at=datetime.now(UTC),
        error=error,
        **({"result": result} if result is not None else {}),
    )
    assert updated is not None
    return updated


# --- read model -----------------------------------------------------------------


async def list_scripts(
    session: AsyncSession,
    *,
    project_id: UUID,
    limit: int = DEFAULT_PAGE_SIZE,
    cursor: str | None = None,
) -> Page[ScriptRecord]:
    """A project's scripts, newest first (keyset-paginated).

    Not ownership-scoped itself - callers check the project belongs to the
    caller first (rule 9), exactly as the ``claim-verifications`` and
    ``sources`` list routes do.
    """
    return await scripts_repo.list_by_project(session, project_id, limit=limit, cursor=cursor)


async def script_word_counts(
    session: AsyncSession, *, project_id: UUID, scripts: Sequence[ScriptRecord]
) -> dict[UUID, int]:
    """The words of each script's stored narration (``domain.script_words.count_words``), for the
    scripts that have any: a pending or failed script has no text and is left out."""
    texts = await scripts_repo.narration_texts_by_script(
        session, project_id=project_id, script_ids=[script.id for script in scripts]
    )
    return {script_id: count_script_words(parts) for script_id, parts in texts.items() if parts}


async def assemble_script_detail(
    session: AsyncSession, *, project_id: UUID, owner_id: UUID, script_id: UUID
) -> ScriptDetail:
    """A script with its segments and, per segment, the verified claims it
    cites. Ownership-scoped (rule 9). Citations are batch-loaded: one query
    for the segment->claim links, one for the claim records, whatever the
    segment count.
    """
    project = await projects_service.get_project(session, project_id=project_id, owner_id=owner_id)

    script = await scripts_repo.get_by_id_for_project(session, script_id, project_id)
    if script is None:
        raise NotFoundError(f"Script {script_id} not found.")

    segments = await scripts_repo.list_segments(session, project_id=project_id, script_id=script_id)
    links = await scripts_repo.list_segment_claims_for_script(
        session, project_id=project_id, script_id=script_id
    )

    claim_ids_by_segment: dict[UUID, list[UUID]] = {}
    for link in links:
        claim_ids_by_segment.setdefault(link.script_segment_id, []).append(
            link.claim_verification_id
        )

    claims_by_id = {
        verification.id: verification
        for verification in await claim_verifications_repo.list_by_ids(
            session,
            project_id=project_id,
            verification_ids=[link.claim_verification_id for link in links],
        )
    }

    return ScriptDetail(
        script=script,
        word_count=count_script_words([segment.narration_text for segment in segments]),
        word_limit=script_word_limit.limit_for_project(project.source_type),
        segments=tuple(
            ScriptSegmentDetail(
                segment=segment,
                claims=tuple(
                    claims_by_id[claim_id]
                    for claim_id in claim_ids_by_segment.get(segment.id, [])
                    if claim_id in claims_by_id
                ),
            )
            for segment in segments
        ),
    )


# --- approve -------------------------------------------------------------------


async def approve_script(
    session: AsyncSession, *, project_id: UUID, owner_id: UUID, script_id: UUID
) -> ScriptRecord:
    """Advance a script from ``draft`` to ``approved``.

    Ownership-scoped (rule 9). Raises
    :class:`~edutoon.core.errors.ConflictError` if the script is in any
    state other than ``draft``. Supersedes any other still-active script for
    the project first (there should be none - ``attach_draft`` already did -
    but this keeps the "one active script" invariant self-healing), then
    audit-logs the approval.
    """
    project = await projects_service.get_project(session, project_id=project_id, owner_id=owner_id)

    script = await scripts_repo.get_by_id_for_project(session, script_id, project_id)
    if script is None:
        raise NotFoundError(f"Script {script_id} not found.")
    if script.status != "draft":
        raise ConflictError(f"Only a draft script can be approved; this one is '{script.status}'.")
    # A Keywords Mode script over the word limit is never approved, whenever and however it was
    # written (a draft saved before the limit existed is still a draft): checked on the stored
    # text. A PDF project's script has no word limit (domain.script_words.word_limit_for).
    await script_word_limit.ensure_within_word_limit(
        session, script_id=script_id, source_type=project.source_type, action="approved"
    )

    await scripts_repo.supersede_active(session, project_id=project_id, except_id=script_id)
    approved = await scripts_repo.set_status(
        session, project_id=project_id, script_id=script_id, status="approved"
    )
    assert approved is not None  # just fetched and ownership-checked

    await audit_logs_service.record_audit_log(
        session,
        action=AUDIT_ACTION_APPROVED,
        entity_type=AUDIT_ENTITY_TYPE,
        entity_id=script_id,
        project_id=project_id,
        actor_id=owner_id,
    )
    return approved
