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

*Which topic a claim counts for* is decided by what the statement is about, never by where it was
filed or what it was extracted for (``domain.topic_alignment.topics_a_claim_teaches``): a claim
counts for the topics whose whole title it uses, or whose title and summary describe it, and only
when it is about none of them for the topic it was extracted for. So

- a heading with another topic's facts under it (regression: "Taxation in PMS" narrating investors'
  goals; "Credit Score" narrating loan applications and loan types) is an **off-topic passage**, and
  its topic is insufficient, never covered;
- a statement about a topic that is narrated under another topic's heading (regression: the
  definition of NAV under "What is a Mutual Fund"; "Hybrid funds" narrated under three other
  headings) counts for the topic it is about, and a topic with no section of its own that is
  taught this way is explained **within another section** (``concise`` at most), never ``omitted``;
- a passage that names one concept with another's claim ("integration testing" citing a
  system-testing claim) is a **concept mismatch**.

Either of the first or the last makes the report incomplete. Where the material was narrated is
kept in each topic's ``segment_indexes`` and its reasons, so nothing is attributed without a trail.

Pure (rule 1): plain data in, plain data out; every threshold is an explicit constant.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal
from uuid import UUID

from edutoon.domain.topic_alignment import (
    topic_names,
    topics_a_claim_teaches,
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


def _share(
    segment: CoverageSegment, topics_of_claim: Mapping[UUID, tuple[UUID, ...]]
) -> dict[UUID, float]:
    """How a segment's time divides between topics: by the claims it cites (a claim about several
    topics divides its part between them), or wholly to the topic it is filed under when it cites
    none that is about a lesson topic."""
    cited = [c for c in segment.claim_ids if topics_of_claim.get(c)]
    if not cited:
        return {segment.topic_id: 1.0} if segment.topic_id is not None else {}
    shares: dict[UUID, float] = {}
    for claim_id in cited:
        owners = topics_of_claim[claim_id]
        part = 1 / len(cited)
        for owner in owners:
            shares[owner] = shares.get(owner, 0.0) + part / len(owners)
    return shares


def _where(places: Mapping[int, str]) -> str:
    """ "passage 8 (under 'What is a Mutual Fund'), passage 17 (under 'Equity funds')"."""
    return ", ".join(
        f"passage {index + 1}" + (f" (under '{title}')" if title else "")
        for index, title in sorted(places.items())
    )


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
    word_limit_topic_ids: Sequence[UUID] = (),
    word_limit: int = 0,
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

    ``word_limit_topic_ids`` are the topics (a subset of the omitted ones, or ones the final cut
    took out of the script) that were left out *to fit the word limit* ``word_limit``: they are
    ``omitted`` like any other, with the word limit as the reason. The report is always judged on
    the script's stored passages, never on what the plan intended.
    """
    word_limit_set = set(word_limit_topic_ids)
    omitted_set = set(omitted_topic_ids) | word_limit_set
    no_evidence_set = set(no_evidence_topic_ids) - omitted_set
    lesson_topic_ids = [
        t for t in lesson_topic_ids if t not in omitted_set and t not in no_evidence_set
    ]
    lesson = set(lesson_topic_ids)
    titles = {topic.id: topic.title for topic in inventory}
    summaries = {topic.id: topic.summary for topic in inventory}
    # Every accepted topic being assessed can be what a statement is about, including one left out
    # of the lesson's own sections: its material may still be narrated under another heading.
    candidates: list[UUID] = list(
        dict.fromkeys([*lesson_topic_ids, *omitted_set, *no_evidence_set])
    )
    names = topic_names(
        {topic_id: titles.get(topic_id, "") for topic_id in candidates},
        list(claim_texts.values()),
        summaries=summaries,
        lesson_title=lesson_title,
    )
    title_text = " ".join([lesson_title, *(titles.get(t, "") for t in lesson_topic_ids)])
    # The topics each statement is about (module docstring). Without extraction topics (an older
    # caller) a statement counts for the topic it was given to.
    given_to: dict[UUID, list[UUID]] = {}
    for topic_id, claims in topic_claims.items():
        for claim_id in claims:
            given_to.setdefault(claim_id, []).append(topic_id)
    known_claims = list(
        dict.fromkeys([*given_to, *(c for s in segments for c in s.claim_ids if c in claim_texts)])
    )
    topics_of_claim: dict[UUID, tuple[UUID, ...]] = {}
    for claim_id in known_claims:
        if claim_extracted_for is None:
            owners = tuple(t for t in given_to.get(claim_id, ())[:1] if t in lesson)
        else:
            owners = tuple(
                UUID(str(t))
                for t in topics_a_claim_teaches(
                    claim_text=claim_texts.get(claim_id, ""),
                    extracted_for=claim_extracted_for.get(claim_id),
                    candidates=candidates,
                    names=names,
                )
            )
        if owners:
            topics_of_claim[claim_id] = owners
    # A passage on "Types of mutual funds" that narrates a statement about "Equity funds" is on its
    # own topic: a statement about a topic also belongs to the sections of that topic's parents. It
    # is not coverage of the parent (a parent is not "full" because its children are narrated).
    parent_of = {topic.id: topic.parent_id for topic in inventory}
    ancestors_of_claim: dict[UUID, tuple[UUID, ...]] = {}
    for claim_id, owners in topics_of_claim.items():
        found: list[UUID] = []
        for owner in owners:
            node, hops = parent_of.get(owner), 0
            while node is not None and hops < len(parent_of):
                if node in candidates and node not in owners and node not in found:
                    found.append(node)
                node, hops = parent_of.get(node), hops + 1
        if found:
            ancestors_of_claim[claim_id] = tuple(found)
    credited_to = topics_of_claim
    claims_of_topic: dict[UUID, list[UUID]] = {}
    for claim_id, owners in credited_to.items():
        if claim_id in given_to:
            for owner in owners:
                claims_of_topic.setdefault(owner, []).append(claim_id)
    filed = {segment.topic_id for segment in segments if segment.topic_id is not None}

    time_of: dict[UUID, float] = {}
    narrated: dict[UUID, set[UUID]] = {}
    seg_index: dict[UUID, list[int]] = {}
    scenes: dict[UUID, int] = {}
    unrendered: set[UUID] = set()
    elsewhere: dict[UUID, dict[int, str]] = {}
    through_sub_topics: dict[UUID, set[UUID]] = {}
    section_of: dict[int, set[UUID]] = {}
    for segment in segments:
        own = set(segment.section_topic_ids) or (
            {segment.topic_id} if segment.topic_id is not None else set()
        )
        section_of[segment.index] = own
        for topic_id, share in _share(segment, topics_of_claim).items():
            time_of[topic_id] = time_of.get(topic_id, 0.0) + share * segment.duration_ms
            seg_index.setdefault(topic_id, []).append(segment.index)
            scenes[topic_id] = scenes.get(topic_id, 0) + segment.scene_count
            if segment.scene_count and not segment.rendered:
                unrendered.add(topic_id)
            if topic_id not in own:
                filed_title = (
                    titles.get(segment.topic_id, "") if segment.topic_id is not None else ""
                )
                elsewhere.setdefault(topic_id, {})[segment.index] = filed_title
        cited_about_topics = [c for c in segment.claim_ids if credited_to.get(c)]
        for claim_id in segment.claim_ids:
            for owner in credited_to.get(claim_id, ()):
                narrated.setdefault(owner, set()).add(claim_id)
            # A section on "Types of mutual funds" explains its topic by narrating what is true of
            # each type: a statement about a sub-topic, narrated under its parent's own heading,
            # is how that parent is explained.
            for ancestor in ancestors_of_claim.get(claim_id, ()):
                if ancestor not in own:
                    continue
                narrated.setdefault(ancestor, set()).add(claim_id)
                through_sub_topics.setdefault(ancestor, set()).add(claim_id)
                owners = credited_to[claim_id]
                time_of[ancestor] = time_of.get(ancestor, 0.0) + segment.duration_ms / len(
                    cited_about_topics
                ) / len(owners)
                if segment.index not in seg_index.setdefault(ancestor, []):
                    seg_index[ancestor].append(segment.index)
                    scenes[ancestor] = scenes.get(ancestor, 0) + segment.scene_count
                    if segment.scene_count and not segment.rendered:
                        unrendered.add(ancestor)

    off_topic: list[OffTopicPassage] = []
    concept_mismatches: list[ConceptMismatch] = []
    off_topic_of: dict[UUID, list[int]] = {}
    if claim_extracted_for is not None:
        # A passage that cites statements and none of them is about any topic of its own section is
        # off-topic: it is credited, by what it says, to the topics it is actually about.
        for segment in segments:
            if segment.topic_id is None:
                continue
            known = [c for c in segment.claim_ids if c in claim_texts]
            if not known:
                continue
            own = section_of[segment.index]
            if any({*credited_to.get(c, ()), *ancestors_of_claim.get(c, ())} & own for c in known):
                continue
            about = (t for c in known for t in credited_to.get(c, ()))
            explains = tuple(dict.fromkeys(t for t in about if t in lesson and t not in own))
            filed_id = segment.topic_id
            off_topic.append(
                OffTopicPassage(
                    segment_index=segment.index,
                    topic_id=filed_id,
                    topic_title=titles.get(filed_id, ""),
                    narration_text=segment.narration_text,
                    explains_topic_ids=explains,
                    explains_titles=tuple(titles.get(t, "") for t in explains),
                )
            )
            off_topic_of.setdefault(filed_id, []).append(segment.index)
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
        said = narrated.get(topic.id, set())
        # What it was given, and anything the script narrated about it that it was not given.
        given = list(
            dict.fromkeys(
                [
                    *claims_of_topic.get(topic.id, ()),
                    *sorted(through_sub_topics.get(topic.id, ())),
                    *sorted(said),
                ]
            )
        )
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
        elif topic.id in omitted_set and not said:
            coverage = "omitted"
            reasons.append(
                f"Left out to fit the {word_limit}-word limit: it could not be explained "
                "properly in the words available."
                if topic.id in word_limit_set and word_limit > 0
                else "Left out so that every topic in the lesson gets a real explanation within "
                "the target length."
            )
        elif topic.id in omitted_set:
            # No section of its own, but the lesson does say it: what the statements are about
            # decides, not which heading they sit under. Never more than concise.
            coverage = "concise" if ms >= MEANINGFUL_MIN_MS else "insufficient"
            why_left_out = (
                f"left out to fit the {word_limit}-word limit"
                if topic.id in word_limit_set and word_limit > 0
                else "left out so that every topic in the lesson gets a real explanation within "
                "the target length"
            )
            reasons.append(
                f"No section of its own ({why_left_out}), but {len(said)} of its verified "
                f"statements {'is' if len(said) == 1 else 'are'} narrated within other sections: "
                + _where(elsewhere.get(topic.id, {}))
                + f". {ms / 1000:.0f} s of narration."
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
        if through_sub_topics.get(topic.id):
            reasons.append(
                f"Explained through {len(through_sub_topics[topic.id])} statement(s) about its "
                "sub-topics narrated under its own heading."
            )
        if topic.id in lesson and elsewhere.get(topic.id):
            reasons.append(
                "Some of its statements are narrated under other headings: "
                + _where(elsewhere[topic.id])
                + "."
            )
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
