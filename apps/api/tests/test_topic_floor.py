"""A lesson topic the support check left under its minimum is brought back up from its own
unnarrated verified claims, read out as they stand - never padded, never repeated
(``domain.topic_floor``, ``services.scripts._topped_up_to_floor``).

Regression (2026-10-30, the 46-page "law buddy" report at 600 s): the plan reserved 23 s for each
of 18 topics, the support check removed 31 unsupported sentences, and 8 topics measured 10-21 s -
"AI Integration" narrated 3 of its 7 verified claims in 10.3 s - while the coverage report called
two of them "full".
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from edutoon.core.config import get_settings
from edutoon.domain.script import ScriptSegmentDraft
from edutoon.domain.topic_floor import FloorClaim, plan_top_ups
from edutoon.providers.llm import Claim
from edutoon.repositories.project_topics import ProjectTopicRecord
from edutoon.services.scripts import _SectionUnit, _topped_up_to_floor

FLOOR = 23_000


def test_a_topic_at_or_over_the_floor_is_left_alone() -> None:
    assert (
        plan_top_ups(["a"], {"a": 23_000}, {"a": [FloorClaim("c1", 5_000)]}, floor_ms=FLOOR) == []
    )


def test_claims_are_added_in_order_only_until_the_floor_is_reached() -> None:
    claims = [FloorClaim(f"c{n}", 5_000) for n in range(4)]
    (plan,) = plan_top_ups(["ai"], {"ai": 10_302}, {"ai": claims}, floor_ms=FLOOR)
    assert plan.claim_ids == ("c0", "c1", "c2")  # 10.3 + 15 s >= 23 s; the fourth is not needed
    assert (plan.before_ms, plan.after_ms, plan.met) == (10_302, 25_302, True)


def test_a_topic_with_no_unnarrated_claim_stays_short_and_says_so() -> None:
    (plan,) = plan_top_ups(["dfd"], {"dfd": 20_561}, {}, floor_ms=FLOOR)
    assert plan.claim_ids == () and plan.met is False and plan.after_ms == 20_561


def test_a_topic_whose_claims_run_out_is_reported_as_not_met() -> None:
    (plan,) = plan_top_ups(["x"], {"x": 5_000}, {"x": [FloorClaim("c", 4_000)]}, floor_ms=FLOOR)
    assert plan.claim_ids == ("c",) and plan.met is False and plan.after_ms == 9_000


def _topic(title: str) -> ProjectTopicRecord:
    now = datetime(2026, 10, 30, tzinfo=UTC)
    return ProjectTopicRecord(
        id=uuid4(), project_id=uuid4(), parent_id=None, title=title, summary=None, position=0,
        depth=0, status="accepted", origin="source", keywords=[], created_at=now, updated_at=now,
    )  # fmt: skip


def _segment(topic: ProjectTopicRecord, text: str, claim_ids: list[str]) -> ScriptSegmentDraft:
    return ScriptSegmentDraft(
        segment_index=0,
        narration_text=text,
        claim_ids=claim_ids,
        estimated_duration_ms=round(len(text.split()) / 135 * 60_000),
        connective=False,
        topic_id=topic.id,
    )


def test_the_service_reads_out_unnarrated_claims_right_after_the_short_topic() -> None:
    settings = get_settings()
    ai, privacy = _topic("AI Integration"), _topic("Privacy and Ethical AI")
    ai_claims = tuple(
        Claim(id=str(uuid4()), text=text)
        for text in (
            "The system integrates OpenAI's GPT model for answering legal questions.",
            "A summarisation model condenses long court judgments into short summaries that a "
            "reader can follow quickly.",
            "Named entity recognition identifies the parties, the courts and the important dates "
            "in uploaded legal documents.",
            "The chatbot answers everyday questions about tenancy, consumer and labour law in "
            "plain and simple language.",
            "Legal queries are classified by their area of law before they are answered by the "
            "matching part of the system.",
        )
    )
    privacy_claims = (Claim(id=str(uuid4()), text="User data is encrypted at rest."),)
    segments = [
        _segment(ai, "The system uses GPT to answer legal questions.", [ai_claims[0].id]),
        _segment(
            privacy,
            "User data is encrypted at rest, and access to it is logged and limited to the "
            "people who need it. Every user can see and delete what the system holds about them, "
            "and nothing is shared with anyone else without their consent being asked first.",
            [privacy_claims[0].id],
        ),
    ]
    units = [
        _SectionUnit(topic=ai, claims=ai_claims, duration_ms=FLOOR, unit_index=0, unit_count=1),
        _SectionUnit(
            topic=privacy, claims=privacy_claims, duration_ms=FLOOR, unit_index=0, unit_count=1
        ),
    ]

    topped, report = _topped_up_to_floor(segments, units, settings)

    added = topped[1:-1]
    assert topped[0] is segments[0] and topped[-1] is segments[1]  # in place, before the next topic
    assert added and all(s.topic_id == ai.id for s in added)
    # Each added passage is one unnarrated claim, word for word, citing exactly that claim.
    for passage, claim in zip(added, ai_claims[1:], strict=False):
        assert passage.claim_ids == [claim.id] and passage.narration_text == claim.text
    assert ai_claims[0].id not in {c for s in added for c in s.claim_ids}  # never a repeat
    entry, short = report
    assert entry["topic"] == "AI Integration" and entry["claims_added"] == len(added) == 3
    assert entry["met"] is True and entry["after_ms"] >= settings.MIN_TOPIC_EXPLANATION_MS
    assert len(added) < len(ai_claims) - 1  # it stopped at the floor; one claim was not needed
    # Its only claim already narrated, the privacy topic has nothing to add: it stays short and
    # the result says so - it is never padded.
    assert short["topic"] == "Privacy and Ethical AI"
    assert (short["claims_added"], short["met"]) == (0, False)


def test_a_shared_section_is_not_topped_up_by_this_rule() -> None:
    settings = get_settings()
    a, b = _topic("Frontend Layer"), _topic("Backend Layer")
    claim = Claim(id=str(uuid4()), text="The frontend is built with React.")
    unit = _SectionUnit(
        topic=a, claims=(claim,), duration_ms=FLOOR, unit_index=0, unit_count=1,
        members=((a, (claim,)), (b, ())),
    )  # fmt: skip
    segments = [_segment(a, "The frontend uses React.", [])]
    assert _topped_up_to_floor(segments, [unit], settings) == (segments, [])


# --- a defining claim first (owner's decision, 2026-10-30) ---------------------------------------


def test_an_unnarrated_definition_is_read_out_before_the_other_claims() -> None:
    claims = [
        FloorClaim("detail-1", 6_000),
        FloorClaim("detail-2", 6_000),
        FloorClaim("definition", 6_000, defines=True),
        FloorClaim("detail-3", 6_000),
    ]
    (plan,) = plan_top_ups(["t"], {"t": 12_000}, {"t": claims}, floor_ms=FLOOR)
    assert plan.claim_ids == ("definition", "detail-1")  # 12 + 6 + 6 s >= 23 s
    assert plan.met


def test_without_a_definition_the_given_order_stands() -> None:
    claims = [FloorClaim("a", 6_000), FloorClaim("b", 6_000), FloorClaim("c", 6_000)]
    (plan,) = plan_top_ups(["t"], {"t": 10_000}, {"t": claims}, floor_ms=FLOOR)
    assert plan.claim_ids == ("a", "b", "c")


def test_the_service_reads_the_topics_own_definition_first_and_never_another_topics() -> None:
    settings = get_settings()
    api, other = _topic("RESTful APIs"), _topic("OCR Layer")
    api_claims = (
        Claim(id=str(uuid4()), text="The API exposes endpoints for documents and queries."),
        Claim(id=str(uuid4()), text="Responses are returned as JSON objects to the client."),
        Claim(id=str(uuid4()), text="A RESTful API is an interface that uses HTTP requests."),
        Claim(id=str(uuid4()), text="Each request carries an authentication token for the user."),
    )
    # The other topic has an unnarrated definition of its own: it must never be borrowed.
    other_claims = (
        Claim(id=str(uuid4()), text="OCR is a technology that reads text from images of pages."),
    )
    segments = [
        _segment(api, "The API exposes endpoints.", [api_claims[0].id]),
        _segment(other, " ".join(["Scanned pages are read on the server."] * 12), []),
    ]
    units = [
        _SectionUnit(topic=api, claims=api_claims, duration_ms=FLOOR, unit_index=0, unit_count=1),
        _SectionUnit(
            topic=other, claims=other_claims, duration_ms=FLOOR, unit_index=0, unit_count=1
        ),
    ]

    topped, report = _topped_up_to_floor(segments, units, settings)

    added = [s for s in topped if s not in segments]
    assert added[0].claim_ids == [api_claims[2].id]  # the definition, before the earlier claims
    assert added[0].narration_text == api_claims[2].text  # word for word
    assert all(s.topic_id == api.id for s in added)
    assert other_claims[0].id not in {c for s in added for c in s.claim_ids}
    (entry,) = report
    assert entry["topic"] == "RESTful APIs" and entry["definition_added"] is True


def test_a_topic_is_judged_at_the_quick_estimate_so_it_really_reaches_the_minimum() -> None:
    # Regression (2026-10-30, "law buddy" v3): four topics counted at the cautious ceiling estimate
    # as reaching 23 s narrated in 19.9-22.2 s, so none of them was topped up.
    from edutoon.domain.script_ceiling import spoken_ms_lower_bound, spoken_ms_upper_bound

    settings = get_settings()
    pauses = {
        "sentence_pause_ms": settings.PIPER_SENTENCE_PAUSE_MS,
        "end_pause_ms": settings.PIPER_SEGMENT_END_PAUSE_MS,
    }
    flow = _topic("Data Flow")
    text = (
        "Users upload documents through the web interface, and the backend stores them securely. "
        "The OCR service then extracts the text so that the language model can read it. "
        "The extracted text is summarised and returned to the user with its key points. "
        "Every step is logged so that administrators can follow what happened to each document."
    )
    assert spoken_ms_upper_bound(text, **pauses) >= FLOOR > spoken_ms_lower_bound(text, **pauses)
    extra = Claim(
        id=str(uuid4()),
        text="Results are saved to the database so that the user can open them again later.",
    )
    unit = _SectionUnit(topic=flow, claims=(extra,), duration_ms=FLOOR, unit_index=0, unit_count=1)
    topped, (entry,) = _topped_up_to_floor([_segment(flow, text, [])], [unit], settings)
    assert entry["claims_added"] == 1 and topped[-1].narration_text == extra.text


# --- a topic's own claims that de-duplication placed elsewhere (2026-10-30, "law buddy" v4) -------


def test_a_topics_own_claim_placed_elsewhere_and_narrated_nowhere_tops_it_up() -> None:
    # Real v4 data: the topic was given 3 of its 8 verified claims and narrated them in 17.1 s;
    # de-duplication had placed Postman, Docker and Vercel under other topics, which never said
    # them.
    settings = get_settings()
    setup, apis = _topic("Development Environment Setup"), _topic("RESTful APIs")
    given = tuple(
        Claim(id=str(uuid4()), text=text)
        for text in (
            "Git and GitHub were employed for version control, enabling team collaboration.",
            "Anaconda/Miniconda was used to manage Python packages and virtual environments.",
            "Jupyter Notebooks were used for developing and testing machine learning models.",
        )
    )
    placed_elsewhere = tuple(
        Claim(id=str(uuid4()), text=text)
        for text in (
            "Postman was utilized to test backend services and ensure API endpoints function "
            "correctly.",
            "Docker was optionally set up to containerize the application for consistent "
            "deployment.",
            "Vercel was used to deploy the Next.js frontend application, ensuring fast access.",
        )
    )
    api_claim = Claim(id=str(uuid4()), text="The API returns JSON responses to the client.")
    segments = [
        _segment(setup, " ".join(c.text for c in given), [c.id for c in given]),
        _segment(apis, " ".join([api_claim.text] * 12), [api_claim.id]),  # long enough itself
    ]
    units = [
        _SectionUnit(topic=setup, claims=given, duration_ms=FLOOR, unit_index=0, unit_count=1),
        _SectionUnit(
            topic=apis,
            claims=(api_claim, *placed_elsewhere),
            duration_ms=FLOOR,
            unit_index=0,
            unit_count=1,
        ),
    ]
    extracted = {setup.id: given + placed_elsewhere, apis.id: (api_claim,)}

    without, (short, *_) = _topped_up_to_floor(segments, units, settings)
    assert short["topic"] == setup.title and short["claims_added"] == 0  # the bug: nothing found

    topped, (entry, *_) = _topped_up_to_floor(segments, units, settings, extracted)
    added = [s for s in topped if s not in segments]
    assert entry["topic"] == setup.title and entry["claims_added"] >= 1
    assert all(s.topic_id == setup.id for s in added)
    assert {s.narration_text for s in added} <= {c.text for c in placed_elsewhere}  # word for word
    assert topped.index(added[0]) == 1  # right after the topic's own passage


def test_a_moved_claim_that_repeats_a_narrated_fact_is_not_read_again() -> None:
    settings = get_settings()
    flow, ocr = _topic("Data Flow Diagram"), _topic("OCR Integration")
    own = Claim(id=str(uuid4()), text="Data flow diagrams show how data moves through the system.")
    repeat = Claim(
        id=str(uuid4()),
        text="OCR processing extracts text from uploaded documents with Tesseract.js.",
    )
    said = Claim(
        id=str(uuid4()),
        text="OCR processing extracts text from uploaded documents using Tesseract.js.",
    )
    segments = [
        _segment(flow, own.text, [own.id]),
        _segment(ocr, " ".join([said.text] * 6), [said.id]),
    ]
    units = [
        _SectionUnit(topic=flow, claims=(own,), duration_ms=FLOOR, unit_index=0, unit_count=1),
        _SectionUnit(topic=ocr, claims=(said,), duration_ms=FLOOR, unit_index=0, unit_count=1),
    ]
    topped, (entry, *_) = _topped_up_to_floor(
        segments, units, settings, {flow.id: (own, repeat), ocr.id: (said,)}
    )
    assert entry["topic"] == flow.title and entry["claims_added"] == 0 and entry["met"] is False
    assert topped == segments


def test_a_claim_is_never_read_out_by_two_topics() -> None:
    # The topic a claim was given is itself short: it keeps the claim, and the topic the claim was
    # extracted for does not read it as well.
    settings = get_settings()
    setup, apis = _topic("Development Environment Setup"), _topic("RESTful APIs")
    own = Claim(id=str(uuid4()), text="Git was used for version control across the whole team.")
    moved = Claim(
        id=str(uuid4()),
        text="Postman was utilized to test backend services and ensure API endpoints work.",
    )
    api_claim = Claim(id=str(uuid4()), text="The API returns JSON responses to the client.")
    segments = [_segment(setup, own.text, [own.id]), _segment(apis, api_claim.text, [api_claim.id])]
    units = [
        _SectionUnit(topic=setup, claims=(own,), duration_ms=FLOOR, unit_index=0, unit_count=1),
        _SectionUnit(
            topic=apis, claims=(api_claim, moved), duration_ms=FLOOR, unit_index=0, unit_count=1
        ),
    ]
    topped, _ = _topped_up_to_floor(
        segments, units, settings, {setup.id: (own, moved), apis.id: (api_claim,)}
    )
    readers = [s.topic_id for s in topped if moved.id in s.claim_ids]
    assert readers == [apis.id]


# --- regression: the whole-script check must know the claims the top-up read out ---------------
# 2026-10-31, "Fundamentals of Deep Learning": the job failed with "Script segment 30 has no
# supported citation and is not marked connective." Claim de-duplication had removed a duplicate
# from every section; the floor top-up gave it back to the topic it was extracted for; the final
# check knew only the sections' claims, dropped the citation and refused the whole script.


def _dedupe_case():
    from edutoon.services.scripts import _final_check_inputs

    topic = _topic("Implementing Autoencoders")
    given = Claim(id=str(uuid4()), text="An autoencoder compresses data into a smaller code.")
    removed = Claim(
        id=str(uuid4()),
        text="The decoder rebuilds the original data from the smaller code of the autoencoder.",
    )
    unit = _SectionUnit(topic=topic, claims=(given,), duration_ms=FLOOR, unit_index=0, unit_count=1)
    return _final_check_inputs, topic, given, removed, unit


def _grounding(topic, *claims):
    from edutoon.domain.script_provenance import GroundingReference

    return GroundingReference(
        topic_texts={topic.id: " ".join([topic.title, *(c.text for c in claims)])},
        frame_text=topic.title,
    )


def test_the_final_check_refused_a_topped_up_claim_that_deduplication_had_removed() -> None:
    from uuid import UUID

    from edutoon.domain.script import ScriptDraft
    from edutoon.domain.script_provenance import UnsourcedSegmentError, filter_and_validate

    final_inputs, topic, given, removed, unit = _dedupe_case()
    passage = _segment(topic, removed.text, [removed.id])  # what the top-up makes
    draft = ScriptDraft(title="t", segments=[passage])
    grounding = _grounding(topic, given)

    # The old input: only the sections' claims. This is the failure, exactly.
    old_supported = {UUID(given.id)}
    old_texts = {UUID(given.id): given.text}
    import pytest

    with pytest.raises(UnsourcedSegmentError, match="Script segment 0 has no supported citation"):
        filter_and_validate(draft, old_supported, 135, grounding=grounding, claim_texts=old_texts)

    supported, texts, new_grounding = final_inputs(
        [unit], {topic.id: (given, removed)}, [passage], grounding
    )
    validated = filter_and_validate(
        draft, supported, 135, grounding=new_grounding, claim_texts=texts
    )
    assert validated.segments[0].claim_verification_ids == (UUID(removed.id),)


def test_only_claims_extracted_for_a_topic_are_ever_added_never_an_invented_citation() -> None:
    from uuid import UUID

    from edutoon.domain.script import ScriptDraft
    from edutoon.domain.script_provenance import UnsourcedSegmentError, filter_and_validate

    final_inputs, topic, given, _, unit = _dedupe_case()
    stranger = Claim(id=str(uuid4()), text="Some fact nobody verified for any topic.")
    passage = _segment(topic, stranger.text, [stranger.id])
    supported, texts, grounding = final_inputs(
        [unit], {topic.id: (given,)}, [passage], _grounding(topic, given)
    )
    assert UUID(stranger.id) not in supported
    import pytest

    with pytest.raises(UnsourcedSegmentError):
        filter_and_validate(
            ScriptDraft(title="t", segments=[passage]),
            supported,
            135,
            grounding=grounding,
            claim_texts=texts,
        )


def test_a_toppped_up_passage_is_still_held_to_figures_and_names_of_its_own_claim() -> None:
    from edutoon.domain.script import ScriptDraft
    from edutoon.domain.script_provenance import UngroundedSegmentError, filter_and_validate

    final_inputs, topic, given, removed, unit = _dedupe_case()
    passage = _segment(topic, removed.text + " It was invented in 1987 by Dr Ravi.", [removed.id])
    supported, texts, grounding = final_inputs(
        [unit], {topic.id: (given, removed)}, [passage], _grounding(topic, given)
    )
    import pytest

    with pytest.raises(UngroundedSegmentError):
        filter_and_validate(
            ScriptDraft(title="t", segments=[passage]),
            supported,
            135,
            grounding=grounding,
            claim_texts=texts,
        )


def test_nothing_changes_when_every_cited_claim_is_already_a_sections_claim() -> None:
    final_inputs, topic, given, removed, unit = _dedupe_case()
    grounding = _grounding(topic, given)
    passage = _segment(topic, given.text, [given.id])
    supported, texts, same = final_inputs(
        [unit], {topic.id: (given, removed)}, [passage], grounding
    )
    assert same is grounding and len(supported) == 1 and len(texts) == 1


def test_a_long_passage_marked_connective_still_needs_a_citation() -> None:
    """The connective rule is unchanged: a hand-off is exempt only while it is short."""
    import pytest

    from edutoon.domain.script import ScriptDraft
    from edutoon.domain.script_provenance import (
        MAX_CONNECTIVE_WORDS,
        UnsourcedSegmentError,
        filter_and_validate,
    )

    topic = _topic("Any")
    long_text = "We move on now. " * (MAX_CONNECTIVE_WORDS // 3 + 2)
    segment = ScriptSegmentDraft(
        segment_index=0,
        narration_text=long_text,
        claim_ids=[],
        estimated_duration_ms=1,
        connective=True,
        topic_id=topic.id,
    )
    with pytest.raises(UnsourcedSegmentError):
        filter_and_validate(ScriptDraft(title="t", segments=[segment]), set(), 135)
    short = ScriptSegmentDraft(
        segment_index=0,
        narration_text="Now let us move on.",
        claim_ids=[],
        estimated_duration_ms=1,
        connective=True,
        topic_id=topic.id,
    )
    filter_and_validate(ScriptDraft(title="t", segments=[short]), set(), 135)
