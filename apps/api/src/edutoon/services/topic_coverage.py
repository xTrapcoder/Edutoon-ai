"""The topic-coverage report for one script - read side (``domain.topic_coverage`` decides).

Assembled fresh on every read, never copied from a job's own result, so it always describes what
exists now: the project's whole topic inventory, the script's segments with their cited claims, each
segment's measured narration (its estimate when there is no audio yet), the scenes the storyboard
made for it, and whether those scenes are in the script's latest rendered video. From the script's
own generation job it takes only what that job froze - which topics the script was written for and
which claims each topic was given - and, from the project's latest topic extraction, how the
inventory was read (every part of the document, and the front matter it set aside).

Architecture (rules 1-3, 9): repositories only, no provider; a project or script the caller does
not own is a 404.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from edutoon.core.errors import NotFoundError
from edutoon.domain.script_closing import has_closing
from edutoon.domain.script_words import count_script_words
from edutoon.domain.topic_coverage import (
    CoverageReport,
    CoverageSegment,
    InventoryTopic,
    assess_coverage,
)
from edutoon.domain.topic_tree import reading_order
from edutoon.repositories import claim_verifications as claim_verifications_repo
from edutoon.repositories import jobs as jobs_repo
from edutoon.repositories import project_topics as project_topics_repo
from edutoon.repositories import render as render_repo
from edutoon.repositories import script_segment_audio as audio_repo
from edutoon.repositories import script_segment_scenes as scenes_repo
from edutoon.repositories import scripts as scripts_repo
from edutoon.repositories.jobs import JobRecord
from edutoon.services import projects as projects_service
from edutoon.services import script_word_limit

GENERATE_SCRIPT_JOB_KIND = "generate_script"
EXTRACT_TOPICS_JOB_KIND = "extract_topics"

# How far back the script's own generation job is looked for: a project rarely has more than a few
# script versions, and a script whose job is beyond this simply falls back to its segments' topics.
_SCRIPT_JOB_LOOKBACK = 50


@dataclass(frozen=True, slots=True)
class InventorySource:
    """How the topic inventory was read (from the latest extraction job), when there is one."""

    windows: int | None
    chars_read: int | None
    chars_total: int | None
    truncated: bool | None
    front_matter_set_aside: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ScriptCoverage:
    script_id: UUID
    report: CoverageReport
    inventory_source: InventorySource
    grouped_sections: bool
    concise_coverage: bool
    """Judged on the stored script's coverage report: some topic of the lesson is only concisely
    explained, or was left out. Never the generation plan's own flag."""
    coverage_repairs: tuple[dict[str, Any], ...]
    output_duration_ms: int | None
    word_count: int
    """The words of the stored narration (``domain.script_words.count_words``)."""
    word_limit: int | None
    """The limit of the project's mode: ``MAX_SCRIPT_WORDS`` in Keywords Mode, ``None`` for a PDF
    project (no word limit)."""
    word_limit_truncated: bool | None
    """Whether the generation cut the written script to fit the limit; ``None`` when the script's
    generation record has no such information (an older script)."""
    conclusion_present: bool
    """Whether the stored script ends in a closing - judged on its last passages' text."""
    word_limit_topic_ids: tuple[UUID, ...]
    """Topics left out to fit the word limit and still without narration in the stored script."""


def _uuids(raw: object) -> list[UUID]:
    if not isinstance(raw, list):
        return []
    found: list[UUID] = []
    for item in raw:
        try:
            found.append(UUID(str(item)))
        except ValueError:
            continue
    return found


def _non_negative_int(raw: object) -> int:
    return raw if isinstance(raw, int) and not isinstance(raw, bool) and raw > 0 else 0


async def _script_job(session: AsyncSession, project_id: UUID, script_id: UUID) -> JobRecord | None:
    jobs = await jobs_repo.list_recent_by_project_kind(
        session, project_id=project_id, kind=GENERATE_SCRIPT_JOB_KIND, limit=_SCRIPT_JOB_LOOKBACK
    )
    for job in jobs:
        if str(job.payload.get("script_id")) == str(script_id):
            return job
    return None


def _inventory_source(job: JobRecord | None) -> InventorySource:
    result = job.result if job is not None and isinstance(job.result, dict) else {}
    aside = result.get("front_matter_set_aside")
    return InventorySource(
        windows=result.get("windows") if isinstance(result.get("windows"), int) else None,
        chars_read=result.get("chars_read") if isinstance(result.get("chars_read"), int) else None,
        chars_total=(
            result.get("chars_total") if isinstance(result.get("chars_total"), int) else None
        ),
        truncated=result.get("truncated") if isinstance(result.get("truncated"), bool) else None,
        front_matter_set_aside=tuple(str(t) for t in aside) if isinstance(aside, list) else (),
    )


def _sections_of(
    result: dict[str, Any], lesson_ids: list[UUID], segments: list[Any]
) -> dict[UUID, tuple[UUID, ...]]:
    """For each topic whose passages are filed under a shared section's first topic, the topics
    that section covers. From the job's own record when it has one (``sections``, since
    2026-10-28); for an older grouped script, each filed topic with the lesson topics after it that
    have no passages of their own (a shared section's topics are consecutive); none otherwise."""
    recorded = result.get("sections")
    found: dict[UUID, tuple[UUID, ...]] = {}
    if isinstance(recorded, list):
        for section in recorded:
            ids = tuple(_uuids(section))
            if len(ids) > 1:
                found[ids[0]] = ids
        return found
    if not result.get("grouped_sections"):
        return found
    filed = {segment.topic_id for segment in segments if segment.topic_id is not None}
    current: list[UUID] = []
    for topic_id in lesson_ids:
        if topic_id in filed:
            if len(current) > 1:
                found[current[0]] = tuple(current)
            current = [topic_id]
        elif current:
            current.append(topic_id)
    if len(current) > 1:
        found[current[0]] = tuple(current)
    return found


async def get_script_coverage(
    session: AsyncSession, *, project_id: UUID, owner_id: UUID, script_id: UUID
) -> ScriptCoverage:
    """The coverage report for ``script_id`` (404 for a project or script not the caller's)."""
    project = await projects_service.get_project(session, project_id=project_id, owner_id=owner_id)
    script = await scripts_repo.get_by_id_for_project(
        session, project_id=project_id, script_id=script_id
    )
    if script is None:
        raise NotFoundError(f"Script {script_id} not found.")

    topics = await project_topics_repo.list_all_by_project(session, project_id)
    ordered = reading_order(topics)
    inventory = [
        InventoryTopic(
            id=topic.id,
            title=topic.title,
            parent_id=topic.parent_id,
            depth=topic.depth,
            status=topic.status,
            origin=topic.origin,
            summary=topic.summary or "",
        )
        for topic in ordered
    ]

    segments = await scripts_repo.list_segments(session, project_id=project_id, script_id=script_id)
    links = await scripts_repo.list_segment_claims_for_script(
        session, project_id=project_id, script_id=script_id
    )
    claims_of: dict[UUID, list[UUID]] = {}
    for link in links:
        claims_of.setdefault(link.script_segment_id, []).append(link.claim_verification_id)

    job = await _script_job(session, project_id, script_id)
    payload = job.payload if job is not None else {}
    result = job.result if job is not None and isinstance(job.result, dict) else {}
    lesson_ids = _uuids(payload.get("topic_ids")) or list(
        dict.fromkeys(s.topic_id for s in segments if s.topic_id is not None)
    )

    raw_topic_claims = result.get("topic_claims")
    topic_claims: dict[UUID, list[UUID]] = {}
    if isinstance(raw_topic_claims, dict):
        for key, value in raw_topic_claims.items():
            try:
                topic_claims[UUID(str(key))] = _uuids(value)
            except ValueError:
                continue
    else:
        # A script written before 2026-10-27 did not record what each topic was given: its topics'
        # own supported claims stand in (they are what the writer was offered, before
        # de-duplication across topics).
        for topic_id in lesson_ids:
            supported = await claim_verifications_repo.list_supported_by_topic(
                session, project_id=project_id, topic_id=topic_id, include_general_knowledge=True
            )
            topic_claims[topic_id] = [claim.id for claim in supported]

    all_claim_ids = {c for claims in topic_claims.values() for c in claims}
    all_claim_ids |= {c for claims in claims_of.values() for c in claims}
    records = await claim_verifications_repo.list_by_ids(
        session, project_id=project_id, verification_ids=sorted(all_claim_ids)
    )
    claim_texts = {record.id: record.claim_text for record in records}
    # Which topic each claim was extracted for: a claim a topic was given counts for it only when it
    # belongs to it (domain.topic_alignment), so a heading with another topic's facts is visible.
    extracted_for = {record.id: record.topic_id for record in records}
    section_of = _sections_of(result, lesson_ids, segments)

    audio = {
        record.script_segment_id: record
        for record in await audio_repo.list_by_script(
            session, project_id=project_id, script_id=script_id
        )
    }
    scene_count: dict[UUID, int] = {}
    for scene in await scenes_repo.list_by_script(
        session, project_id=project_id, script_id=script_id
    ):
        scene_count[scene.script_segment_id] = scene_count.get(scene.script_segment_id, 0) + 1

    outputs = await render_repo.list_outputs_for_script(
        session, project_id=project_id, script_id=script_id
    )
    latest = max(outputs, key=lambda o: o.updated_at) if outputs else None
    rendered_segments: set[UUID] = set()
    if latest is not None:
        rendered_segments = {
            scene.script_segment_id
            for scene in await render_repo.list_output_scenes(session, output_id=latest.id)
        }

    coverage_segments: list[CoverageSegment] = []
    for segment in segments:
        record = audio.get(segment.id)
        measured_ms = (
            record.measured_duration_ms if record is not None and record.status == "ready" else None
        )
        coverage_segments.append(
            CoverageSegment(
                id=segment.id,
                index=segment.segment_index,
                topic_id=segment.topic_id,
                claim_ids=tuple(claims_of.get(segment.id, ())),
                duration_ms=(
                    measured_ms if measured_ms is not None else segment.estimated_duration_ms
                ),
                measured=measured_ms is not None,
                scene_count=scene_count.get(segment.id, 0),
                rendered=segment.id in rendered_segments,
                narration_text=segment.narration_text,
                section_topic_ids=section_of.get(segment.topic_id, ())
                if segment.topic_id is not None
                else (),
            )
        )

    raw_selection = result.get("topic_selection")
    selection: dict[str, object] = raw_selection if isinstance(raw_selection, dict) else {}
    raw_limit = result.get("word_limit")
    limit_record: dict[str, object] = raw_limit if isinstance(raw_limit, dict) else {}
    # The word limit belongs to Keywords Mode. A PDF project's script may have been planned under
    # the 500-word limit before that was corrected (its job result still says so); that stored
    # history is ignored on read - nothing is rewritten - so it is never reported as a word-limit
    # cut or omission. The mode comes from the project record.
    mode_limit = script_word_limit.limit_for_project(project.source_type)
    if mode_limit is None:
        limit_record = {}
        selection = {**selection, "word_limited": False}
    # The limit shown (in the per-topic reasons, and as ``ScriptCoverage.word_limit``) is the
    # authoritative current one - the same ``MAX_SCRIPT_WORDS`` ``stored_word_check`` enforces on
    # approval, narration, the storyboard and rendering - never the figure the job happened to be
    # planned under. What the job *did* (``truncated``, the topics it cut) is generation history and
    # is reported as recorded; the stored record's own ``limit`` is deliberately not displayed.
    word_limit = mode_limit or 0
    truncated = limit_record.get("truncated")
    # Topics left out to fit the word limit: the selection's omissions when the limit bounded the
    # plan, and the topics the final cut took out entirely. Both are only *names* of topics; whether
    # a topic is explained is still decided from the stored passages (domain.topic_coverage).
    word_limit_ids = _uuids(limit_record.get("topics_cut_ids"))
    if selection.get("word_limited") is True:
        word_limit_ids = [*_uuids(selection.get("omitted_topic_ids")), *word_limit_ids]
    report = assess_coverage(
        inventory=inventory,
        lesson_topic_ids=lesson_ids,
        topic_claims=topic_claims,
        claim_texts=claim_texts,
        segments=coverage_segments,
        rendered_output=latest is not None,
        claim_extracted_for=extracted_for,
        lesson_title=project.title,
        omitted_topic_ids=_uuids(selection.get("omitted_topic_ids")),
        no_evidence_topic_ids=_uuids(selection.get("no_evidence_topic_ids")),
        # The minimum the script's own selection reserved for each topic (absent before 2026-10-29).
        min_topic_ms=_non_negative_int(selection.get("min_topic_ms")),
        word_limit_topic_ids=word_limit_ids,
        word_limit=word_limit,
    )
    extraction = await jobs_repo.get_latest_by_project_kind(
        session, project_id=project_id, kind=EXTRACT_TOPICS_JOB_KIND
    )
    repairs = result.get("coverage_repairs")
    return ScriptCoverage(
        script_id=script_id,
        report=report,
        inventory_source=_inventory_source(extraction),
        grouped_sections=bool(result.get("grouped_sections", False)),
        concise_coverage=any(
            topic.coverage in ("concise", "omitted")
            for topic in report.topics
            if topic.coverage != "excluded"
        ),
        coverage_repairs=tuple(r for r in repairs if isinstance(r, dict))
        if isinstance(repairs, list)
        else (),
        output_duration_ms=latest.duration_ms if latest is not None else None,
        word_count=count_script_words([segment.narration_text for segment in segments]),
        word_limit=script_word_limit.limit_for_project(project.source_type),
        word_limit_truncated=truncated if isinstance(truncated, bool) else None,
        conclusion_present=bool(segments) and has_closing(segments[-1].narration_text),
        word_limit_topic_ids=tuple(
            topic.topic_id
            for topic in report.topics
            if topic.coverage == "omitted" and topic.topic_id in set(word_limit_ids)
        ),
    )
