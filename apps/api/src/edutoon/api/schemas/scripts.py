"""Request/response schemas for ``/v1/projects/{project_id}/scripts``.

``status`` is a ``Literal`` mirroring the ``ck_scripts_status`` CHECK
constraint in migration 0007 exactly - the same status machine the
repository and service layers drive (``pending -> draft -> approved``, plus
``failed`` / ``superseded``).

``ScriptGenerateRequest`` carries no fields yet: generation takes its
parameters from configuration, not the caller. It exists so an unknown field
in the request body is still rejected with a 422 (rule 10) rather than
silently ignored, and as the extension point for future per-run options.

The per-segment ``claims`` on a script's detail view are the traceability
link back to the Evidence Engine: each is the verified claim a segment's
narration was allowed to draw on. ``VerdictStatus`` is imported from the
claim-verifications schema so the two surfaces cannot drift.
"""

from __future__ import annotations

from dataclasses import asdict
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from edutoon.api.schemas.claim_verifications import VerdictStatus
from edutoon.domain.script_words import OVER_LIMIT_HEADLINE
from edutoon.repositories.scripts import ScriptRecord
from edutoon.services.scripts import ScriptDetail
from edutoon.services.topic_coverage import ScriptCoverage

ScriptStatus = Literal["pending", "draft", "approved", "failed", "superseded"]


class ScriptGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _word_limit_fields(word_count: int | None, word_limit: int | None) -> dict[str, object]:
    over = None if word_count is None or word_limit is None else word_count > word_limit
    return {
        "word_count": word_count,
        "word_limit": word_limit,
        "over_word_limit": over,
        "word_limit_message": OVER_LIMIT_HEADLINE.format(limit=word_limit) if over else None,
    }


class ScriptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    status: ScriptStatus
    llm_model: str
    estimated_duration_ms: int | None
    measured_duration_ms: int | None
    created_at: datetime
    updated_at: datetime
    word_count: int | None = None
    """The words of the stored narration, counted the one way the web app counts them
    (``domain.script_words``). Filled on a script's own views (list and detail); ``None`` where the
    script is only embedded, and for a script with no text yet."""
    word_limit: int | None = None
    """The most words a script may hold (``MAX_SCRIPT_WORDS``), where ``word_count`` is given."""
    over_word_limit: bool | None = None
    """Whether the *stored* text holds more words than ``word_limit`` - a historical draft written
    before the limit, say. Such a script is shown as needing regeneration and cannot be approved,
    narrated, storyboarded or rendered. ``None`` where ``word_count`` is not given."""
    word_limit_message: str | None = None
    """One sentence for the owner when ``over_word_limit`` is true; otherwise ``None``."""

    @classmethod
    def from_record(
        cls,
        record: ScriptRecord,
        *,
        word_count: int | None = None,
        word_limit: int | None = None,
    ) -> ScriptResponse:
        return cls.model_validate({**asdict(record), **_word_limit_fields(word_count, word_limit)})


class ScriptListResponse(BaseModel):
    items: list[ScriptResponse]
    next_cursor: str | None


class CitedClaimResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    claim_text: str
    status: VerdictStatus
    rationale: str | None
    created_at: datetime


class ScriptSegmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    segment_index: int
    narration_text: str
    estimated_duration_ms: int
    topic_id: UUID | None
    created_at: datetime
    claims: list[CitedClaimResponse]


class ScriptDetailResponse(ScriptResponse):
    segments: list[ScriptSegmentResponse]

    @classmethod
    def from_detail(cls, detail: ScriptDetail) -> ScriptDetailResponse:
        return cls.model_validate(
            {
                **asdict(detail.script),
                **_word_limit_fields(detail.word_count, detail.word_limit),
                "segments": [
                    {
                        **asdict(segment_detail.segment),
                        "claims": [
                            CitedClaimResponse.model_validate(claim)
                            for claim in segment_detail.claims
                        ],
                    }
                    for segment_detail in detail.segments
                ],
            }
        )


CoverageClass = Literal[
    "full", "concise", "insufficient", "missing", "excluded", "omitted", "no_evidence"
]


class TopicCoverageResponse(BaseModel):
    """One inventoried topic and what the lesson did with it (``domain.topic_coverage``)."""

    topic_id: UUID
    title: str
    depth: int
    status: str
    coverage: CoverageClass
    claims_given: int
    claims_narrated: int
    narration_ms: int
    definition_available: bool
    definition_narrated: bool
    segment_indexes: list[int]
    scene_count: int
    rendered: bool
    reasons: list[str]
    off_topic_segment_indexes: list[int]
    below_minimum: bool


class OffTopicPassageResponse(BaseModel):
    """A passage filed under one topic's heading whose cited claims all belong to other topics."""

    segment_index: int
    topic_id: UUID
    topic_title: str
    narration_text: str
    explains_titles: list[str]


class ConceptMismatchResponse(BaseModel):
    """A passage naming a concept ("integration testing") its cited claims do not state."""

    segment_index: int
    topic_id: UUID | None
    topic_title: str
    narration_text: str
    concepts: list[str]


class CoverageCountsResponse(BaseModel):
    full: int
    concise: int
    insufficient: int
    missing: int
    excluded: int
    omitted: int
    no_evidence: int


class InventorySourceResponse(BaseModel):
    """How the topic inventory was read by the latest extraction: in how many parts, how much of
    the document, and which front matter it set aside. ``None`` fields mean the extraction predates
    whole-document reading (2026-10-27) or there is none."""

    windows: int | None
    chars_read: int | None
    chars_total: int | None
    truncated: bool | None
    front_matter_set_aside: list[str]


class CoverageRepairResponse(BaseModel):
    topic: str
    claim: str


class ScriptCoverageResponse(BaseModel):
    """The topic-coverage report for one script, computed fresh on every read. ``complete`` is true
    only when every topic in the lesson is covered at least concisely, has scenes and - when a video
    exists - is in it, and no passage is off-topic or names a concept its claims do not state; it is
    never inferred from a topic's name appearing."""

    script_id: UUID
    complete: bool
    inventory_count: int
    lesson_topic_count: int
    counts: CoverageCountsResponse
    narration_ms: int
    rendered_output: bool
    output_duration_ms: int | None
    grouped_sections: bool
    concise_coverage: bool
    min_topic_ms: int
    """The lesson's minimum narration per topic (0 when the script set none)."""
    below_minimum_count: int
    """Lesson topics explained with less than ``min_topic_ms`` of narration."""
    coverage_repairs: list[CoverageRepairResponse]
    inventory_source: InventorySourceResponse
    topics: list[TopicCoverageResponse]
    off_topic: list[OffTopicPassageResponse]
    concept_mismatches: list[ConceptMismatchResponse]
    word_count: int
    """Words of the stored narration; the same count the script itself reports."""
    word_limit: int | None
    """The word limit of the project's mode: 500 in Keywords Mode, ``None`` for a PDF project."""
    over_word_limit: bool
    """True for a Keywords Mode script stored over the limit: it needs regenerating and goes no
    further. Always false when ``word_limit`` is ``None``."""
    word_limit_truncated: bool | None
    """Whether generation had to cut the written text to fit the limit; ``None`` when unknown."""
    conclusion_present: bool
    """Whether the stored script ends in a closing."""
    topics_covered: int
    """Lesson topics with meaningful narration in the stored script (``full`` plus ``concise``)."""
    topics_omitted: int
    """Accepted topics left out of the stored script (``omitted``), for any reason."""
    topics_omitted_for_word_limit: list[str]
    """Titles of the omitted topics that were left out to fit the word limit."""

    @classmethod
    def from_coverage(cls, coverage: ScriptCoverage) -> ScriptCoverageResponse:
        report = coverage.report
        source = coverage.inventory_source
        return cls(
            script_id=coverage.script_id,
            complete=report.complete,
            inventory_count=report.inventory_count,
            lesson_topic_count=report.lesson_topic_count,
            counts=CoverageCountsResponse(**dict(report.counts)),
            narration_ms=report.narration_ms,
            rendered_output=report.rendered_output,
            output_duration_ms=coverage.output_duration_ms,
            grouped_sections=coverage.grouped_sections,
            concise_coverage=coverage.concise_coverage,
            word_count=coverage.word_count,
            word_limit=coverage.word_limit,
            over_word_limit=coverage.word_limit is not None
            and coverage.word_count > coverage.word_limit,
            word_limit_truncated=coverage.word_limit_truncated,
            conclusion_present=coverage.conclusion_present,
            topics_covered=report.counts["full"] + report.counts["concise"],
            topics_omitted=report.counts["omitted"],
            topics_omitted_for_word_limit=[
                topic.title
                for topic in report.topics
                if topic.topic_id in set(coverage.word_limit_topic_ids)
            ],
            min_topic_ms=report.min_topic_ms,
            below_minimum_count=report.below_minimum_count,
            coverage_repairs=[
                CoverageRepairResponse(topic=str(r.get("topic", "")), claim=str(r.get("claim", "")))
                for r in coverage.coverage_repairs
            ],
            inventory_source=InventorySourceResponse(
                windows=source.windows,
                chars_read=source.chars_read,
                chars_total=source.chars_total,
                truncated=source.truncated,
                front_matter_set_aside=list(source.front_matter_set_aside),
            ),
            topics=[
                TopicCoverageResponse(
                    topic_id=t.topic_id,
                    title=t.title,
                    depth=t.depth,
                    status=t.status,
                    coverage=t.coverage,
                    claims_given=t.claims_given,
                    claims_narrated=t.claims_narrated,
                    narration_ms=t.narration_ms,
                    definition_available=t.definition_available,
                    definition_narrated=t.definition_narrated,
                    segment_indexes=list(t.segment_indexes),
                    scene_count=t.scene_count,
                    rendered=t.rendered,
                    reasons=list(t.reasons),
                    off_topic_segment_indexes=list(t.off_topic_segment_indexes),
                    below_minimum=t.below_minimum,
                )
                for t in report.topics
            ],
            off_topic=[
                OffTopicPassageResponse(
                    segment_index=o.segment_index,
                    topic_id=o.topic_id,
                    topic_title=o.topic_title,
                    narration_text=o.narration_text,
                    explains_titles=list(o.explains_titles),
                )
                for o in report.off_topic
            ],
            concept_mismatches=[
                ConceptMismatchResponse(
                    segment_index=c.segment_index,
                    topic_id=c.topic_id,
                    topic_title=c.topic_title,
                    narration_text=c.narration_text,
                    concepts=list(c.concepts),
                )
                for c in report.concept_mismatches
            ],
        )
