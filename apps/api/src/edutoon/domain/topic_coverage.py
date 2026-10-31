"""How well each topic is covered, from the inventory to the rendered video - pure domain logic.

A topic named in a heading is not a topic taught. This module decides, for every topic a project's
extraction found, how much of the lesson actually explains it, and says so in plain classes:

- ``full``: at least :data:`FULL_MIN_CLAIMS` of its verified claims (or all it has, if fewer) are
  narrated, over at least :data:`FULL_MIN_MS` of narration, and its definition is narrated when it
  has one;
- ``concise``: at least one of its claims is narrated over at least :data:`MEANINGFUL_MIN_MS`;
- ``insufficient``: it is in the script but none of its claims is narrated, or only for moments;
- ``missing``: it was accepted for the lesson and nothing in the script is about it;
- ``omitted``: accepted, but left out so that every topic in the lesson gets a real explanation
  within the target (``domain.topic_selection``) - reported, never counted as covered;
- ``no_evidence``: accepted, but no statement about it could be verified against the source, so the
  lesson does not teach it - reported, never taught from nothing;
- ``excluded``: the owner did not accept it (rejected, or never reviewed) - not in the lesson by
  the owner's choice, and listed so the inventory stays complete.

*What a topic got* is measured, never inferred from a title: a passage's time is shared between the
topics whose claims it cites (a passage citing two claims of topic A and one of topic B gives A two
thirds of its time); a passage citing nothing - an introduction or a hand-off - counts for the topic
it is filed under, but no claim of it is "narrated". Time is the segment's measured audio when there
is one, otherwise its estimate. The same topic is then followed into the storyboard (does any scene
show its passages?) and the rendered video (is every such scene in the current output?).

*Which topic a claim counts for* is not taken on trust from what the script's generation gave each
topic either: a claim counts for a topic only when it belongs to it - extracted for it, or named by
its title (``domain.topic_alignment.claim_belongs_to``). A claim a topic was given that is about
another topic counts for the topic it was extracted for. So a heading with another topic's facts
under it (regression: "Taxation in PMS" narrating investors' goals) is reported as an
**off-topic passage**, and its topic as insufficient, never as covered; and a passage that names one
concept with another's claim ("integration testing" citing a system-testing claim) is reported as a
**concept mismatch**. Either makes the report incomplete.

Pure (rule 1): plain data in, plain data out; every threshold is an explicit constant.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from edutoon.domain.topic_alignment import (
    AlignmentSegment,
    claim_belongs_to,
    off_topic_segments,
    topic_names,
    unnamed_concepts,
)

CoverageClass = Literal[
    "full", "concise", "insufficient", "missing", "excluded", "omitted", "no_evidence"
]

FULL_MIN_CLAIMS = 3
FULL_MIN_MS = 20_000
MEANINGFUL_MIN_MS = 5_000

# A claim that says what something *is* - the definition a beginner needs first.
_DEFINITION = re.compile(
    r"\b(?:is|are)\s+(?:a|an|the|defined|known|called|used|any|one)\b|\brefers? to\b|\bmeans?\b"
    r"|\bis\s+defined\b|\bdefinition\b|\bstands for\b",
    re.IGNORECASE,
)


def is_definition(claim_text: str) -> bool:
    """Whether a claim reads as a definition ("A portfolio manager is a ...", "X refers to ...")."""
    return bool(_DEFINITION.search(claim_text))


@dataclass(frozen=True, slots=True)
class InventoryTopic:
    id: UUID
    title: str
    parent_id: UUID | None
    depth: int
    status: str  # proposed | accepted | rejected
    origin: str  # source | user | suggested
    summary: str = ""


@dataclass(frozen=True, slots=True)
class CoverageSegment:
    id: UUID
    index: int
    topic_id: UUID | None
    claim_ids: tuple[UUID, ...]
    duration_ms: int
    measured: bool
    scene_count: int
    rendered: bool
    narration_text: str = ""
    section_topic_ids: tuple[UUID, ...] = ()
    """The topics of the section this passage belongs to, when it is shared by several; empty for a
    section of one topic (its filed topic)."""


@dataclass(frozen=True, slots=True)
class OffTopicPassage:
    """A passage filed under ``topic_id`` whose cited claims all belong to other topics."""

    segment_index: int
    topic_id: UUID
    topic_title: str
    narration_text: str
    explains_topic_ids: tuple[UUID, ...]
    explains_titles: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class ConceptMismatch:
    """A passage naming a concept ("integration testing") its cited claims do not state."""

    segment_index: int
    topic_id: UUID | None
    topic_title: str
    narration_text: str
    concepts: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TopicCoverage:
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
    segment_indexes: tuple[int, ...]
    scene_count: int
    rendered: bool
    reasons: tuple[str, ...] = field(default_factory=tuple)
    off_topic_segment_indexes: tuple[int, ...] = ()
    below_minimum: bool = False
    """In the lesson and explained, but with less narration than the lesson's own minimum per topic
    (``min_topic_ms``) - reported, never passed off as a full explanation."""


@dataclass(frozen=True, slots=True)
class CoverageReport:
    topics: tuple[TopicCoverage, ...]
    counts: Mapping[str, int]
    inventory_count: int
    lesson_topic_count: int
    narration_ms: int
    rendered_output: bool
    complete: bool
    """``True`` only when every topic in the lesson is covered at least concisely, every one of
    them has scenes, when a video exists every such scene is in it, and no passage is off-topic or
    names a concept its claims do not state."""
    off_topic: tuple[OffTopicPassage, ...] = ()
    concept_mismatches: tuple[ConceptMismatch, ...] = ()
    min_topic_ms: int = 0
    """The lesson's minimum narration per topic (``0``: none was set)."""
    below_minimum_count: int = 0
    """How many lesson topics are explained with less than ``min_topic_ms`` of narration."""


def _share(segment: CoverageSegment, topic_of_claim: Mapping[UUID, UUID]) -> dict[UUID, float]:
    """How a segment's time divides between topics: by the claims it cites, or wholly to the topic
    it is filed under when it cites none that belongs to a lesson topic."""
    owners = [topic_of_claim[c] for c in segment.claim_ids if c in topic_of_claim]
    if not owners:
        return {segment.topic_id: 1.0} if segment.topic_id is not None else {}
    shares: dict[UUID, float] = {}
    for owner in owners:
        shares[owner] = shares.get(owner, 0.0) + 1 / len(owners)
    return shares


def assess_coverage(
    *,
    inventory: Sequence[InventoryTopic],
    lesson_topic_ids: Sequence[UUID],
    topic_claims: Mapping[UUID, Sequence[UUID]],
    claim_texts: Mapping[UUID, str],
    segments: Sequence[CoverageSegment],
    rendered_output: bool,
    claim_extracted_for: Mapping[UUID, UUID | None] | None = None,
    lesson_title: str = "",
    omitted_topic_ids: Sequence[UUID] = (),
    no_evidence_topic_ids: Sequence[UUID] = (),
    min_topic_ms: int = 0,
) -> CoverageReport:
    """The coverage of every inventoried topic.

    ``lesson_topic_ids`` are the topics the script was written for (its job's frozen set);
    ``topic_claims`` the verified claims each was given (after de-duplication). A topic in the
    inventory but not in the lesson is ``excluded`` when the owner did not accept it, and
    ``missing`` when it is accepted but the script predates it.

    With ``claim_extracted_for`` (each claim's extraction topic), a claim counts only for a topic
    it belongs to (module docstring), and off-topic passages and concept mismatches are reported.
    Without it every given claim counts for the topic it was given to.

    With ``min_topic_ms`` (the lesson's minimum per topic, ``MIN_TOPIC_EXPLANATION_MS`` when topics
    were selected to fit it), a topic explained with less narration than that is never ``full`` and
    is marked ``below_minimum`` with the time it got: the plan reserved the minimum, but the checks
    that remove unsupported sentences can leave a topic shorter, and that must be said.
    """
    omitted_set = set(omitted_topic_ids)
    no_evidence_set = set(no_evidence_topic_ids) - omitted_set
    lesson_topic_ids = [
        t for t in lesson_topic_ids if t not in omitted_set and t not in no_evidence_set
    ]
    lesson = set(lesson_topic_ids)
    titles = {topic.id: topic.title for topic in inventory}
    summaries = {topic.id: topic.summary for topic in inventory}
    names = topic_names(
        {topic_id: titles.get(topic_id, "") for topic_id in lesson_topic_ids},
        list(claim_texts.values()),
        summaries=summaries,
        lesson_title=lesson_title,
    )
    title_text = " ".join([lesson_title, *(titles.get(t, "") for t in lesson_topic_ids)])
    topic_of_claim: dict[UUID, UUID] = {}
    for topic_id, claims in topic_claims.items():
        for claim_id in claims:
            owner: UUID | None = topic_id
            if claim_extracted_for is not None and not claim_belongs_to(
                topic_id,
                claim_text=claim_texts.get(claim_id, ""),
                extracted_for=claim_extracted_for.get(claim_id),
                names=names,
            ):
                extracted = claim_extracted_for.get(claim_id)
                owner = extracted if extracted in lesson else None
            if owner is not None:
                topic_of_claim.setdefault(claim_id, owner)
    filed = {segment.topic_id for segment in segments if segment.topic_id is not None}

    time_of: dict[UUID, float] = {}
    narrated: dict[UUID, set[UUID]] = {}
    seg_index: dict[UUID, list[int]] = {}
    scenes: dict[UUID, int] = {}
    unrendered: set[UUID] = set()
    for segment in segments:
        for topic_id, share in _share(segment, topic_of_claim).items():
            time_of[topic_id] = time_of.get(topic_id, 0.0) + share * segment.duration_ms
            seg_index.setdefault(topic_id, []).append(segment.index)
            scenes[topic_id] = scenes.get(topic_id, 0) + segment.scene_count
            if segment.scene_count and not segment.rendered:
                unrendered.add(topic_id)
        for claim_id in segment.claim_ids:
            owner = topic_of_claim.get(claim_id)
            if owner is not None:
                narrated.setdefault(owner, set()).add(claim_id)

    off_topic: list[OffTopicPassage] = []
    concept_mismatches: list[ConceptMismatch] = []
    off_topic_of: dict[UUID, list[int]] = {}
    if claim_extracted_for is not None:
        text_of = {segment.index: segment.narration_text for segment in segments}
        for flagged in off_topic_segments(
            [
                AlignmentSegment(
                    index=segment.index,
                    topic_id=segment.topic_id,
                    claim_ids=segment.claim_ids,
                    section_topic_ids=segment.section_topic_ids,
                )
                for segment in segments
            ],
            claim_texts=claim_texts,
            extracted_for=claim_extracted_for,
            names=names,
            lesson_topic_ids=list(lesson_topic_ids),
        ):
            filed_id = UUID(str(flagged.topic_id))
            explains = tuple(UUID(str(t)) for t in flagged.cited_topic_ids)
            off_topic.append(
                OffTopicPassage(
                    segment_index=flagged.index,
                    topic_id=filed_id,
                    topic_title=titles.get(filed_id, ""),
                    narration_text=text_of.get(flagged.index, ""),
                    explains_topic_ids=explains,
                    explains_titles=tuple(titles.get(t, "") for t in explains),
                )
            )
            off_topic_of.setdefault(filed_id, []).append(flagged.index)
        for segment in segments:
            cited = [claim_texts[c] for c in segment.claim_ids if c in claim_texts]
            concepts = unnamed_concepts(segment.narration_text, cited, title_text=title_text)
            if concepts:
                concept_mismatches.append(
                    ConceptMismatch(
                        segment_index=segment.index,
                        topic_id=segment.topic_id,
                        topic_title=titles.get(segment.topic_id, "") if segment.topic_id else "",
                        narration_text=segment.narration_text,
                        concepts=concepts,
                    )
                )

    results: list[TopicCoverage] = []
    for topic in inventory:
        given = list(topic_claims.get(topic.id, ()))
        said = narrated.get(topic.id, set())
        ms = round(time_of.get(topic.id, 0.0))
        definitions = [c for c in given if is_definition(claim_texts.get(c, ""))]
        definition_narrated = any(c in said for c in definitions)
        reasons: list[str] = []
        coverage: CoverageClass
        if topic.id in no_evidence_set:
            coverage = "no_evidence"
            reasons.append(
                "Accepted, but no statement about it could be verified against your material, so "
                "the lesson does not teach it."
            )
        elif topic.id in omitted_set:
            coverage = "omitted"
            reasons.append(
                "Left out so that every topic in the lesson gets a real explanation within the "
                "target length."
            )
        elif topic.id not in lesson:
            if topic.status != "accepted":
                coverage = "excluded"
                reasons.append(
                    "Rejected by the owner." if topic.status == "rejected" else "Not accepted."
                )
            else:
                coverage = "missing"
                reasons.append("Accepted after this script was written - write a new version.")
        elif not said and ms == 0 and topic.id not in filed:
            coverage = "missing"
            reasons.append("Nothing in the script is about this topic.")
        elif not said and ms == 0:
            coverage = "insufficient"
            reasons.append(
                "Its heading is in the script, but the passages under it explain other topics' "
                "verified statements, not its own."
            )
        elif not said:
            coverage = "insufficient"
            reasons.append("Named in the script, but none of its verified statements is narrated.")
        elif ms < MEANINGFUL_MIN_MS:
            coverage = "insufficient"
            reasons.append(f"Only {ms / 1000:.1f} s of narration explains it.")
        else:
            wanted = min(FULL_MIN_CLAIMS, len(given)) if given else FULL_MIN_CLAIMS
            full = len(said) >= wanted and ms >= max(FULL_MIN_MS, min_topic_ms)
            if definitions and not definition_narrated:
                full = False
                reasons.append("Its definition is not narrated.")
            if full:
                coverage = "full"
            else:
                coverage = "concise"
                if len(said) < wanted:
                    reasons.append(f"{len(said)} of its {len(given)} verified statements narrated.")
                if ms < FULL_MIN_MS:
                    reasons.append(f"{ms / 1000:.0f} s of narration.")
        below_minimum = (
            topic.id in lesson
            and coverage in ("full", "concise")
            and min_topic_ms > 0
            and ms < min_topic_ms
        )
        if below_minimum:
            why = (
                f"all {len(given)} of its verified statements are narrated and the source says no "
                "more about it"
                if given and len(said) >= len(given)
                else "its other statements could not be said in supported words"
            )
            reasons.append(
                f"Below the lesson's minimum of {min_topic_ms / 1000:.0f} s per topic: "
                f"{ms / 1000:.1f} s of narration, because {why}."
            )
        if off_topic_of.get(topic.id):
            shown = ", ".join(str(index + 1) for index in off_topic_of[topic.id])
            reasons.append(f"Passage {shown} under its heading explains another topic.")
        in_lesson = topic.id in lesson
        topic_scenes = scenes.get(topic.id, 0)
        if in_lesson and coverage in ("full", "concise") and topic_scenes == 0:
            reasons.append("No scene shows it yet.")
        results.append(
            TopicCoverage(
                topic_id=topic.id,
                title=topic.title,
                depth=topic.depth,
                status=topic.status,
                coverage=coverage,
                claims_given=len(given),
                claims_narrated=len(said),
                narration_ms=ms,
                definition_available=bool(definitions),
                definition_narrated=definition_narrated,
                segment_indexes=tuple(sorted(set(seg_index.get(topic.id, [])))),
                scene_count=topic_scenes,
                rendered=rendered_output and topic_scenes > 0 and topic.id not in unrendered,
                reasons=tuple(reasons),
                off_topic_segment_indexes=tuple(off_topic_of.get(topic.id, [])),
                below_minimum=below_minimum,
            )
        )

    counts: dict[str, int] = {"full": 0, "concise": 0, "insufficient": 0, "missing": 0}
    counts["excluded"] = 0
    counts["omitted"] = 0
    counts["no_evidence"] = 0
    for result in results:
        counts[result.coverage] += 1
    in_lesson_results = [r for r in results if r.topic_id in lesson]
    complete = bool(in_lesson_results) and all(
        r.coverage in ("full", "concise")
        and r.scene_count > 0
        and (r.rendered or not rendered_output)
        for r in in_lesson_results
    )
    complete = complete and not off_topic and not concept_mismatches
    return CoverageReport(
        topics=tuple(results),
        counts=counts,
        inventory_count=len(results),
        lesson_topic_count=len(in_lesson_results),
        narration_ms=sum(segment.duration_ms for segment in segments),
        rendered_output=rendered_output,
        complete=complete,
        off_topic=tuple(off_topic),
        concept_mismatches=tuple(concept_mismatches),
        min_topic_ms=min_topic_ms,
        below_minimum_count=sum(1 for r in in_lesson_results if r.below_minimum),
    )
