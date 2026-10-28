"""How well each topic is covered, from the inventory to the rendered video - pure domain logic.

A topic named in a heading is not a topic taught. This module decides, for every topic a project's
extraction found, how much of the lesson actually explains it, and says so in plain classes:

- ``full``: at least :data:`FULL_MIN_CLAIMS` of its verified claims (or all it has, if fewer) are
  narrated, over at least :data:`FULL_MIN_MS` of narration, and its definition is narrated when it
  has one;
- ``concise``: at least one of its claims is narrated over at least :data:`MEANINGFUL_MIN_MS`;
- ``insufficient``: it is in the script but none of its claims is narrated, or only for moments;
- ``missing``: it was accepted for the lesson and nothing in the script is about it;
- ``excluded``: the owner did not accept it (rejected, or never reviewed) - not in the lesson by
  the owner's choice, and listed so the inventory stays complete.

*What a topic got* is measured, never inferred from a title: a passage's time is shared between the
topics whose claims it cites (a passage citing two claims of topic A and one of topic B gives A two
thirds of its time); a passage citing nothing - an introduction or a hand-off - counts for the topic
it is filed under, but no claim of it is "narrated". Time is the segment's measured audio when there
is one, otherwise its estimate. The same topic is then followed into the storyboard (does any scene
show its passages?) and the rendered video (is every such scene in the current output?).

Pure (rule 1): plain data in, plain data out; every threshold is an explicit constant.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

CoverageClass = Literal["full", "concise", "insufficient", "missing", "excluded"]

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
    them has scenes, and - when a video exists - every such scene is in it."""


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
) -> CoverageReport:
    """The coverage of every inventoried topic.

    ``lesson_topic_ids`` are the topics the script was written for (its job's frozen set);
    ``topic_claims`` the verified claims each was given (after de-duplication). A topic in the
    inventory but not in the lesson is ``excluded`` when the owner did not accept it, and
    ``missing`` when it is accepted but the script predates it.
    """
    lesson = set(lesson_topic_ids)
    topic_of_claim: dict[UUID, UUID] = {}
    for topic_id, claims in topic_claims.items():
        for claim_id in claims:
            topic_of_claim.setdefault(claim_id, topic_id)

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

    results: list[TopicCoverage] = []
    for topic in inventory:
        given = list(topic_claims.get(topic.id, ()))
        said = narrated.get(topic.id, set())
        ms = round(time_of.get(topic.id, 0.0))
        definitions = [c for c in given if is_definition(claim_texts.get(c, ""))]
        definition_narrated = any(c in said for c in definitions)
        reasons: list[str] = []
        coverage: CoverageClass
        if topic.id not in lesson:
            if topic.status != "accepted":
                coverage = "excluded"
                reasons.append(
                    "Rejected by the owner." if topic.status == "rejected" else "Not accepted."
                )
            else:
                coverage = "missing"
                reasons.append("Accepted after this script was written - write a new version.")
        elif not said and ms == 0:
            coverage = "missing"
            reasons.append("Nothing in the script is about this topic.")
        elif not said:
            coverage = "insufficient"
            reasons.append("Named in the script, but none of its verified statements is narrated.")
        elif ms < MEANINGFUL_MIN_MS:
            coverage = "insufficient"
            reasons.append(f"Only {ms / 1000:.1f} s of narration explains it.")
        else:
            wanted = min(FULL_MIN_CLAIMS, len(given)) if given else FULL_MIN_CLAIMS
            full = len(said) >= wanted and ms >= FULL_MIN_MS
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
            )
        )

    counts: dict[str, int] = {"full": 0, "concise": 0, "insufficient": 0, "missing": 0}
    counts["excluded"] = 0
    for result in results:
        counts[result.coverage] += 1
    in_lesson_results = [r for r in results if r.topic_id in lesson]
    complete = bool(in_lesson_results) and all(
        r.coverage in ("full", "concise")
        and r.scene_count > 0
        and (r.rendered or not rendered_output)
        for r in in_lesson_results
    )
    return CoverageReport(
        topics=tuple(results),
        counts=counts,
        inventory_count=len(results),
        lesson_topic_count=len(in_lesson_results),
        narration_ms=sum(segment.duration_ms for segment in segments),
        rendered_output=rendered_output,
        complete=complete,
    )
