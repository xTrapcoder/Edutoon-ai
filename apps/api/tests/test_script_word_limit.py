"""The hard 500-word limit on a script, end to end through the generation service
(``domain.script_words``; ``MAX_SCRIPT_WORDS``).

Owner's rule (2026-11-06): a script over the limit keeps its **first 500 words, in order, and
nothing after them**. No topic or passage is chosen, reordered, rewritten or added. Regression: the
keywords-only "Data Science" project (8-minute target) was saved as a 937-word, 77-passage draft.
These tests drive the real service against the test database with a stand-in writer (no provider is
called) and check the limit on the text *as stored*, never on a figure the job reports. Every figure
here is counted from the database; the expected text is built independently, word by word."""

from __future__ import annotations

from uuid import uuid4

import pytest

from edutoon.core.config import get_settings
from edutoon.core.errors import ConflictError
from edutoon.domain import general_knowledge as gk
from edutoon.domain.script_provenance import ValidatedScriptDraft, ValidatedScriptSegment
from edutoon.domain.script_words import (
    OVER_LIMIT_HEADLINE,
    ScriptTooLongError,
    count_script_words,
    count_words,
)
from edutoon.repositories import claim_verifications as claim_verifications_repo
from edutoon.repositories import jobs as jobs_repo
from edutoon.repositories import project_topics as project_topics_repo
from edutoon.repositories import projects as projects_repo
from edutoon.repositories import scripts as scripts_repo
from edutoon.repositories import users as users_repo
from edutoon.services import render as render_service
from edutoon.services import script_audio as script_audio_service
from edutoon.services import scripts as scripts_service
from edutoon.services import storyboard as storyboard_service
from edutoon.services.script_word_limit import OVER_LIMIT_REASON
from tests.test_services_scripts import (
    SCRIPT_MODEL,
    _mock_llm,
    _project_with_topics,
    _segment,
)

pytestmark = pytest.mark.provider_mocked

LIMIT = 500

CLAIM = (
    "Machine learning lets a computer find patterns in examples instead of following fixed rules."
)

# Distinct, plain sentences built from the claim's own words - no figures, no proper names - so a
# passage made of them cites the claim honestly and passes the script's provenance rules.
SENTENCES = [
    "Machine learning lets a computer find patterns in examples instead of following fixed rules.",
    "A computer that learns from examples can notice patterns that are hard to write as rules.",
    "Machine learning programs improve when they are shown more examples of the patterns to find.",
    "Instead of fixed rules, the computer looks for patterns in the examples it is given.",
    "Each new example helps the computer refine the patterns that it has already found.",
    "A rule written by hand cannot cover every example, but learned patterns often can.",
    "Machine learning is a way of finding patterns without writing every rule in advance.",
    "The computer compares examples with one another and keeps the patterns that repeat.",
    "Fixed rules stay the same, while patterns learned from examples can change with new data.",
    "That is why a computer can find patterns in examples that no person listed as rules.",
    "Good examples matter, because the patterns a computer finds depend on what it is shown.",
    "Machine learning turns many examples into patterns that a computer can apply again.",
]


def _passage(first: int, sentences: int = 6) -> str:
    """``sentences`` distinct sentences, starting at ``first`` in the bank (about 16 words each)."""
    return " ".join(SENTENCES[(first + i) % len(SENTENCES)] for i in range(sentences))


def _keep_repeated_sentences(patch) -> None:
    """These tests build long scripts out of repeated sentences. Their subject is the word limit,
    so the removal of repeated sentences (``domain.repetition``, tested on its own) is switched off:
    otherwise the script under test would never be long."""
    patch.setattr(
        scripts_service, "drop_repeated_explanations", lambda segments, **_: (segments, [])
    )


@pytest.fixture(autouse=True)
def _repeats_stay(monkeypatch):
    _keep_repeated_sentences(monkeypatch)


@pytest.fixture(autouse=True)
def _the_real_limit_and_no_correction_pass(monkeypatch):
    monkeypatch.setenv("MAX_SCRIPT_WORDS", str(LIMIT))
    monkeypatch.setenv("MAX_SCRIPT_CORRECTION_ATTEMPTS", "0")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def _keyword_project(db_session, *, claim_text: str = CLAIM, **project_fields):
    """A keywords-only project (``source_type: topic``) with one accepted topic holding a
    general-knowledge claim - the "Data Science" shape, with its real 8-minute target."""
    owner = await users_repo.create(db_session, email=f"{uuid4()}@example.com")
    project = await projects_repo.create(
        db_session,
        owner_id=owner.id,
        title="Machine learning",
        source_type="topic",
        target_duration_ms=project_fields.pop("target_duration_ms", 480_000),
        **project_fields,
    )
    topic = await project_topics_repo.create(
        db_session, project_id=project.id, title="Machine learning", status="accepted", position=0
    )
    claim = await claim_verifications_repo.create(
        db_session,
        project_id=project.id,
        claim_text=claim_text,
        status=gk.STATUS,
        embedding_model=gk.EMBEDDING_MODEL_NONE,
        llm_model=SCRIPT_MODEL,
        rationale=gk.RATIONALE,
        topic_id=topic.id,
    )
    return owner, project, topic, claim


async def _generate(db_session, monkeypatch, owner, project, sections_by_topic, *, key="k-1"):
    enq = await scripts_service.enqueue_script_generation(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key=key
    )
    llm, _outline, section = _mock_llm(monkeypatch, sections_by_topic=sections_by_topic)
    job = await scripts_service.run_generate_script_job(db_session, llm, job_id=enq.job.id)
    return enq, job, section


async def _stored_words(db_session, script_id) -> int:
    """The words of the script as persisted - read back from the database."""
    return count_script_words(await scripts_repo.narration_texts(db_session, script_id=script_id))


# --- helpers for the rule itself ----------------------------------------------------------------


def _words(texts) -> list[str]:
    """The words of passages, in order - built here, independently of the code under test."""
    return " ".join(texts).split()


async def _stored_texts(db_session, script_id) -> list[str]:
    return await scripts_repo.narration_texts(db_session, script_id=script_id)


@pytest.fixture
def no_closing(monkeypatch):
    """The fixed closing is a passage the service appends; leave it out where the expected text is
    simply the writer's own passages."""
    monkeypatch.setenv("SCRIPT_FIXED_CLOSING", "false")
    get_settings.cache_clear()


def _is_subsequence(part: list[str], whole: list[str]) -> bool:
    """Whether ``part`` is ``whole`` with some passages removed - nothing reordered or reworded."""
    remaining = iter(whole)
    return all(any(text == candidate for candidate in remaining) for text in part)


def _without_the_budget_safeguards(patch) -> None:
    """Switch off the two stages that bring a script within the limit before it is saved (whole
    passages out, then the first-N-words cut), to prove the *final gate* on its own."""
    from edutoon.domain.script_ceiling import CeilingTrim

    patch.setattr(
        scripts_service,
        "trim_to_ceiling",
        lambda passages, *_, **__: CeilingTrim(
            kept=tuple(range(len(passages))), removed=(), total_ms=0, within_ceiling=False
        ),
    )
    patch.setattr(
        scripts_service,
        "_truncate_to_word_limit",
        lambda segments, **_: (list(segments), {"limit": LIMIT}),
    )


async def _legacy_draft(db_session, owner, project, topic, *, words: int = 937, approved=False):
    """A script saved before the limit existed: ``words`` words in short passages, stored the way
    such a draft was (no ``max_words``). Optionally approved by hand, as an old one may be."""
    pending = await scripts_service.enqueue_script_generation(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key=f"legacy-{uuid4()}"
    )
    texts, remaining, n = [], words, 1
    while remaining > 0:
        size = min(12, remaining)
        texts.append(" ".join(f"w{k}" for k in range(n, n + size)) + ".")
        n += size
        remaining -= size
    legacy = ValidatedScriptDraft(
        title="Legacy",
        segments=tuple(
            ValidatedScriptSegment(
                segment_index=index,
                narration_text=text,
                connective=True,
                claim_verification_ids=(),
                estimated_duration_ms=1,
                topic_id=topic.id,
            )
            for index, text in enumerate(texts)
        ),
        estimated_duration_ms=1,
    )
    await scripts_repo.attach_draft(
        db_session, project_id=project.id, script_id=pending.script.id, draft=legacy
    )  # no max_words: the way a draft was stored before the limit
    if approved:
        await scripts_repo.set_status(
            db_session, project_id=project.id, script_id=pending.script.id, status="approved"
        )
    return pending.script, texts


# --- exactly 500 and under: accepted unchanged --------------------------------------------------


async def test_a_single_keyword_script_under_the_limit_is_saved_untouched(db_session, monkeypatch):
    # A two-minute target plans one section, so the stand-in writer's reply is used once.
    owner, project, topic, claim = await _keyword_project(db_session, target_duration_ms=120_000)
    passages = [_passage(0, 3), _passage(3, 3), _passage(6, 3)]  # about 150 words
    sections = {topic.id: [[_segment(text, [str(claim.id)]) for text in passages]]}

    enq, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    stored = await scripts_repo.list_segments(
        db_session, project_id=project.id, script_id=enq.script.id
    )
    assert [s.narration_text for s in stored[1:]] == passages  # nothing removed or reworded
    assert stored[0].narration_text == gk.LESSON_NOTICE  # the fixed spoken notice stays first
    words = await _stored_words(db_session, enq.script.id)
    assert 100 < words < LIMIT
    assert job.result["word_count"] == words  # the job's figure is the stored figure
    report = job.result["word_limit"]
    assert (report["limit"], report["words_before"], report["words_after"]) == (LIMIT, words, words)
    assert report["truncated"] is False and report["words_removed"] == 0
    assert (await scripts_repo.get_by_id(db_session, enq.script.id)).status == "draft"


async def test_a_script_of_exactly_500_words_is_accepted_unchanged(
    db_session, monkeypatch, no_closing
):
    monkeypatch.setenv("SCRIPT_FIT_TO_TARGET", "false")
    get_settings.cache_clear()
    owner, project, topic, claim = await _keyword_project(db_session, target_duration_ms=120_000)
    notice = count_words(gk.LESSON_NOTICE)
    # Passages of 10 words each, then one sized so the whole lesson is exactly 500 words.
    ten = "Machine learning finds patterns in many examples of data."
    assert count_words(ten) == 9
    ten = ten + " Always."
    assert count_words(ten) == 10
    passages = [ten] * ((LIMIT - notice) // 10)
    last = " ".join(["Machine"] * (LIMIT - notice - 10 * len(passages)))
    if last:
        passages.append(last + ".")
    sections = {topic.id: [[_segment(text, [str(claim.id)]) for text in passages]]}

    enq, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    texts = await _stored_texts(db_session, enq.script.id)
    assert texts[1:] == passages  # every passage, character for character
    assert count_script_words(texts) == LIMIT
    assert job.result["word_limit"]["truncated"] is False


# --- more than 500: the first 500 words, in order, and nothing after ----------------------------


@pytest.mark.parametrize("fit_to_target", ["false", "true"])
async def test_a_writer_that_overshoots_is_brought_within_500_by_whole_passages(
    db_session, monkeypatch, no_closing, fit_to_target
):
    """The word budget (``domain.script_budget``): a script over the limit loses whole passages -
    never a fragment - so it still ends on a complete sentence, and the first-N-words cut (the last
    resort) does not run."""
    monkeypatch.setenv("SCRIPT_FIT_TO_TARGET", fit_to_target)
    get_settings.cache_clear()
    owner, project, topic, claim = await _keyword_project(db_session)
    passages = [_passage(i, 6) for i in range(8)]  # roughly 800 words
    written = [gk.LESSON_NOTICE, *passages]
    assert len(_words(written)) > 650
    sections = {topic.id: [[_segment(text, [str(claim.id)]) for text in passages]]}

    enq, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    texts = await _stored_texts(db_session, enq.script.id)
    assert count_script_words(texts) <= LIMIT
    assert _is_subsequence(texts, written)  # every kept passage is the writer's own, whole
    assert texts[0] == gk.LESSON_NOTICE  # the spoken notice is never cut
    assert all(text.rstrip().endswith(".") for text in texts)  # no passage ends mid-sentence
    removed = [text for text in written if text not in texts]
    assert removed
    report = job.result["word_limit"]
    assert report["truncated"] is True and report["hard_cut"] is False
    assert report["words_before"] == len(_words(written))
    assert report["words_after"] == count_script_words(texts) == job.result["word_count"]
    # Whole passages left out by the length fitting (planned for the same 500 words) or by the
    # word-budget trim - between them, exactly the passages that are gone.
    assert report["budget"]["passages_trimmed"] + len(job.result["target_fit"]["removed"]) == len(
        removed
    )
    assert report["budget"]["words_written"] == report["words_before"]


async def test_937_words_from_the_writer_end_within_500_in_a_new_script(
    db_session, monkeypatch, no_closing
):
    owner, project, topic, claim = await _keyword_project(db_session)
    passages = [_passage(i, 6) for i in range(11)]
    written = [gk.LESSON_NOTICE, *passages]
    assert len(_words(written)) >= 937
    sections = {topic.id: [[_segment(text, [str(claim.id)]) for text in passages]]}

    enq, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    texts = await _stored_texts(db_session, enq.script.id)
    assert count_script_words(texts) <= LIMIT
    assert _is_subsequence(texts, written)
    assert job.result["word_limit"]["words_before"] >= 937
    assert await _stored_words(db_session, enq.script.id) == job.result["word_count"]


async def test_an_overlong_single_passage_is_cut_after_its_500th_word(
    db_session, monkeypatch, no_closing
):
    """No sentence is spared or rewritten: the passage simply ends at the 500th word of the script,
    with the spoken notice counted as the words it is."""
    owner, project, topic, claim = await _keyword_project(db_session)
    giant = " ".join(SENTENCES[i % len(SENTENCES)] for i in range(44))
    assert count_words(giant) > 560
    sections = {topic.id: [[_segment(giant, [str(claim.id)])]]}

    enq, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    texts = await _stored_texts(db_session, enq.script.id)
    assert _words(texts) == _words([gk.LESSON_NOTICE, giant])[:LIMIT]
    assert giant.startswith(texts[-1])
    assert job.result["word_limit"]["cut_passage"] is not None


async def test_one_enormous_sentence_is_cut_at_a_word_not_failed(
    db_session, monkeypatch, no_closing
):
    """Previously a script that could not be condensed by sentences failed; now it is simply cut."""
    owner, project, topic, claim = await _keyword_project(db_session)
    one_sentence = " ".join(["machine learning finds patterns in examples"] * 120) + "."
    sections = {topic.id: [[_segment(one_sentence, [str(claim.id)])]]}

    enq, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    texts = await _stored_texts(db_session, enq.script.id)
    assert _words(texts) == _words([gk.LESSON_NOTICE, one_sentence])[:LIMIT]
    assert not texts[-1].endswith(".")  # cut where the word count says, not at a sentence


# --- topics are never chosen: the lesson is cut where it is, whichever topics that falls in -----

TOPICS = [
    ("Sorting", "Sorting arranges items in a chosen order."),
    ("Searching", "Searching finds one item among many items."),
    ("Graphs", "Graphs connect points with lines."),
    ("Stacks", "Stacks add and remove items at one end."),
    ("Queues", "Queues serve items in the order they arrive."),
    ("Trees", "Trees organise items in branches."),
    ("Hashing", "Hashing maps items to storage slots."),
    ("Recursion", "Recursion solves a problem by solving smaller problems."),
    ("Arrays", "Arrays store items side by side."),
    ("Pointers", "Pointers hold the address of an item."),
]


def _topic_prose(claim_text: str, sentences: int) -> list[str]:
    lowered = claim_text[0].lower() + claim_text[1:]
    frames = [
        "{claim}",
        "In other words, {lowered}",
        "A learner can picture it this way: {lowered}",
        "That is why this idea matters to every beginner: {lowered}",
        "Put plainly, {lowered}",
        "It helps to remember that {lowered}",
    ]
    return [
        frames[i % len(frames)].format(claim=claim_text, lowered=lowered) for i in range(sentences)
    ]


async def test_ten_topics_are_cut_by_position_not_by_choice(db_session, monkeypatch, no_closing):
    owner, project, topics, claims_by_topic = await _project_with_topics(
        db_session,
        [(title, [claim]) for title, claim in TOPICS],
        target_duration_ms=480_000,
        source_type="topic",
    )
    sections, written = {}, []
    for topic, (_, claim_text) in zip(topics, TOPICS, strict=True):
        claim = claims_by_topic[topic.id][0]
        passage = " ".join(_topic_prose(claim_text, 6))  # about 80 words per topic
        sections[topic.id] = [[_segment(passage, [str(claim.id)])]]
        written.append(passage)

    enq, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    stored = await scripts_repo.list_segments(
        db_session, project_id=project.id, script_id=enq.script.id
    )
    texts = [segment.narration_text for segment in stored]
    assert _words(texts) == _words(written)[:LIMIT]
    # The limit selected nothing: no topic was omitted by selection, and the topics that remain are
    # exactly the first ones, in order - the later ones are simply past the 500th word.
    assert job.result["topic_selection"]["omitted"] == []
    kept_topics = [segment.topic_id for segment in stored]
    assert kept_topics == [topic.id for topic in topics][: len(kept_topics)]
    assert 1 < len(kept_topics) < len(topics)


# --- planning is not changed by the limit -------------------------------------------------------


async def test_an_eight_minute_target_is_planned_inside_the_word_budget(db_session, monkeypatch):
    """The lesson is planned for the length 500 words allow (domain.script_budget), not for the
    eight minutes asked: the project's target is left as it was set, and the plan says the limit,
    not the target, bounded the lesson."""
    owner, project, topic, claim = await _keyword_project(db_session, target_duration_ms=480_000)
    sections = {topic.id: [[_segment(_passage(0, 3), [str(claim.id)])]]}

    _, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    assert job.result["target_duration_ms"] == 480_000
    assert job.result["word_limit"]["word_limited"] is True
    # 500 words at the configured pace, in whole milliseconds.
    expected = 500 * 60_000 // get_settings().SCRIPT_WORDS_PER_MINUTE
    assert job.result["word_limit"]["planned_target_ms"] == expected < 480_000
    assert job.result["target_fit"]["target_ms"] == expected


async def test_a_short_target_is_not_word_limited(db_session, monkeypatch):
    owner, project, topic, claim = await _keyword_project(db_session, target_duration_ms=120_000)
    sections = {topic.id: [[_segment(_passage(0, 3), [str(claim.id)])]]}

    _, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    assert job.result["word_limit"]["word_limited"] is False
    assert job.result["word_limit"]["planned_target_ms"] == 120_000


# --- the final gate: nothing over the limit is ever saved ---------------------------------------


async def test_the_final_gate_fails_a_job_whose_script_is_still_over_and_saves_nothing(
    db_session, monkeypatch
):
    """Defence in depth: if the cut ever left a script over the limit, the job fails and nothing is
    stored as ready."""
    owner, project, topic, claim = await _keyword_project(db_session)
    passages = [_passage(i, 6) for i in range(8)]
    sections = {topic.id: [[_segment(text, [str(claim.id)]) for text in passages]]}
    _without_the_budget_safeguards(monkeypatch)

    enq, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)

    assert job.status == "failed"
    assert "words" in job.error and str(LIMIT) in job.error
    assert (await scripts_repo.get_by_id(db_session, enq.script.id)).status == "failed"
    assert await scripts_repo.narration_texts(db_session, script_id=enq.script.id) == []


async def test_a_failed_generation_never_touches_the_approved_script(db_session, monkeypatch):
    owner, project, topic, claim = await _keyword_project(db_session)
    good = {topic.id: [[_segment(_passage(0, 3), [str(claim.id)])]]}
    first, first_job, _ = await _generate(db_session, monkeypatch, owner, project, good, key="a")
    assert first_job.status == "succeeded", first_job.error
    await scripts_service.approve_script(
        db_session, project_id=project.id, owner_id=owner.id, script_id=first.script.id
    )
    _without_the_budget_safeguards(monkeypatch)
    bad = {topic.id: [[_segment(_passage(i, 6), [str(claim.id)]) for i in range(8)]]}

    second, second_job, _ = await _generate(db_session, monkeypatch, owner, project, bad, key="b")

    assert second_job.status == "failed"
    assert (await scripts_repo.get_by_id(db_session, second.script.id)).status == "failed"
    assert (await scripts_repo.get_by_id(db_session, first.script.id)).status == "approved"


async def test_the_repository_refuses_to_store_a_script_over_the_limit_and_rolls_back(
    db_session, monkeypatch
):
    """The final gate, on the stored text: ``attach_draft(max_words=...)`` reads the segments back
    from the database, and a script over the limit rolls the whole attachment back - the script
    stays ``pending``, no segment is kept, the approved script is not superseded."""
    owner, project, topic, claim = await _keyword_project(db_session)
    good = {topic.id: [[_segment(_passage(0, 3), [str(claim.id)])]]}
    first, first_job, _ = await _generate(db_session, monkeypatch, owner, project, good, key="a")
    approved = await scripts_service.approve_script(
        db_session, project_id=project.id, owner_id=owner.id, script_id=first.script.id
    )
    pending = await scripts_service.enqueue_script_generation(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key="b"
    )
    too_long = ValidatedScriptDraft(
        title="Too long",
        segments=tuple(
            ValidatedScriptSegment(
                segment_index=index,
                narration_text=_passage(index, 6),
                connective=True,
                claim_verification_ids=(),
                estimated_duration_ms=1,
                topic_id=topic.id,
            )
            for index in range(8)
        ),
        estimated_duration_ms=1,
    )

    with pytest.raises(ScriptTooLongError) as raised:
        await scripts_repo.attach_draft(
            db_session,
            project_id=project.id,
            script_id=pending.script.id,
            draft=too_long,
            max_words=LIMIT,
        )

    assert raised.value.words > LIMIT and raised.value.limit == LIMIT
    assert (await scripts_repo.get_by_id(db_session, pending.script.id)).status == "pending"
    assert await scripts_repo.narration_texts(db_session, script_id=pending.script.id) == []
    assert (await scripts_repo.get_by_id(db_session, approved.id)).status == "approved"


# --- a legacy over-limit script: kept as it is, and kept out of everything downstream -----------


async def test_a_937_word_legacy_draft_cannot_be_approved_and_is_left_untouched(db_session):
    owner, project, topic, claim = await _keyword_project(db_session)
    script, texts = await _legacy_draft(db_session, owner, project, topic, words=937)
    assert await _stored_words(db_session, script.id) == 937

    with pytest.raises(ConflictError) as raised:
        await scripts_service.approve_script(
            db_session, project_id=project.id, owner_id=owner.id, script_id=script.id
        )

    assert OVER_LIMIT_HEADLINE.format(limit=LIMIT) in raised.value.message
    assert "937 words" in raised.value.message
    assert raised.value.details == {
        "reason": OVER_LIMIT_REASON,
        "word_count": 937,
        "word_limit": LIMIT,
    }
    # Historical data: still a draft, with exactly the text it had - nothing cut, nothing deleted.
    assert (await scripts_repo.get_by_id(db_session, script.id)).status == "draft"
    assert await _stored_texts(db_session, script.id) == texts


async def test_a_legacy_over_limit_script_cannot_enter_narration_even_if_it_was_approved(
    db_session,
):
    owner, project, topic, claim = await _keyword_project(db_session)
    script, _ = await _legacy_draft(db_session, owner, project, topic, approved=True)
    jobs_before = len((await jobs_repo.list_by_project(db_session, project.id)).items)

    with pytest.raises(ConflictError) as raised:
        await script_audio_service.enqueue_synthesis(
            db_session,
            project_id=project.id,
            owner_id=owner.id,
            script_id=script.id,
            idempotency_key="narrate",
        )

    assert raised.value.details["reason"] == OVER_LIMIT_REASON
    assert "narrated" in raised.value.message
    assert len((await jobs_repo.list_by_project(db_session, project.id)).items) == jobs_before


async def test_a_legacy_over_limit_script_cannot_be_storyboarded(db_session):
    owner, project, topic, claim = await _keyword_project(db_session)
    script, _ = await _legacy_draft(db_session, owner, project, topic, approved=True)
    jobs_before = len((await jobs_repo.list_by_project(db_session, project.id)).items)

    with pytest.raises(ConflictError) as raised:
        await storyboard_service.enqueue_storyboard_generation(
            db_session,
            project_id=project.id,
            owner_id=owner.id,
            script_id=script.id,
            idempotency_key="storyboard",
        )

    assert raised.value.details["reason"] == OVER_LIMIT_REASON
    assert len((await jobs_repo.list_by_project(db_session, project.id)).items) == jobs_before


async def test_a_legacy_over_limit_script_cannot_be_rendered(db_session):
    owner, project, topic, claim = await _keyword_project(db_session)
    script, _ = await _legacy_draft(db_session, owner, project, topic, approved=True)
    jobs_before = len((await jobs_repo.list_by_project(db_session, project.id)).items)

    with pytest.raises(ConflictError) as raised:
        await render_service.enqueue_render(
            db_session,
            project_id=project.id,
            owner_id=owner.id,
            script_id=script.id,
            orientation="horizontal",
            quality="high",
            idempotency_key="render",
        )

    assert raised.value.details["reason"] == OVER_LIMIT_REASON
    assert len((await jobs_repo.list_by_project(db_session, project.id)).items) == jobs_before


async def test_a_script_within_the_limit_is_not_blocked_by_the_gate(db_session):
    owner, project, topic, claim = await _keyword_project(db_session)
    script, _ = await _legacy_draft(db_session, owner, project, topic, words=LIMIT)

    approved = await scripts_service.approve_script(
        db_session, project_id=project.id, owner_id=owner.id, script_id=script.id
    )

    assert approved.status == "approved"  # exactly the limit is allowed


# --- status transitions -------------------------------------------------------------------------


async def test_the_statuses_run_pending_then_draft_then_approved(db_session, monkeypatch):
    owner, project, topic, claim = await _keyword_project(db_session)
    sections = {topic.id: [[_segment(_passage(0, 3), [str(claim.id)])]]}

    enq = await scripts_service.enqueue_script_generation(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key="s"
    )
    assert enq.script.status == "pending"
    assert (await jobs_repo.get_by_id(db_session, enq.job.id)).status == "queued"

    llm, _, _ = _mock_llm(monkeypatch, sections_by_topic=sections)
    job = await scripts_service.run_generate_script_job(db_session, llm, job_id=enq.job.id)
    assert job.status == "succeeded"
    assert (await scripts_repo.get_by_id(db_session, enq.script.id)).status == "draft"

    approved = await scripts_service.approve_script(
        db_session, project_id=project.id, owner_id=owner.id, script_id=enq.script.id
    )
    assert approved.status == "approved"
    assert await _stored_words(db_session, approved.id) <= LIMIT
    with pytest.raises(ConflictError, match="Only a draft script"):
        await scripts_service.approve_script(
            db_session, project_id=project.id, owner_id=owner.id, script_id=approved.id
        )


# --- retry and duplicate jobs -------------------------------------------------------------------


async def test_the_same_key_replays_one_job_and_a_retry_after_failure_makes_a_new_one(
    db_session, monkeypatch
):
    owner, project, topic, claim = await _keyword_project(db_session)

    first = await scripts_service.enqueue_script_generation(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key="same"
    )
    replay = await scripts_service.enqueue_script_generation(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key="same"
    )
    assert replay.replayed is True
    assert (replay.job.id, replay.script.id) == (first.job.id, first.script.id)  # no duplicate job
    page = await jobs_repo.list_by_project(db_session, project.id)
    assert [j.kind for j in page.items].count("generate_script") == 1

    # The job fails (the final gate finds a script still over the limit) ...
    with monkeypatch.context() as patch:
        _without_the_budget_safeguards(patch)
        long = {topic.id: [[_segment(_passage(i, 6), [str(claim.id)]) for i in range(8)]]}
        llm, _, _ = _mock_llm(monkeypatch, sections_by_topic=long)
        failed = await scripts_service.run_generate_script_job(db_session, llm, job_id=first.job.id)
    assert failed.status == "failed"
    assert (await scripts_repo.get_by_id(db_session, first.script.id)).status == "failed"

    # ... and a retry (a new key) is a new script and job, which succeeds; the failed one stays.
    retry = await scripts_service.enqueue_script_generation(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key="retry"
    )
    assert retry.replayed is False and retry.script.id != first.script.id
    llm, _, _ = _mock_llm(
        monkeypatch, sections_by_topic={topic.id: [[_segment(_passage(0, 3), [str(claim.id)])]]}
    )
    succeeded = await scripts_service.run_generate_script_job(db_session, llm, job_id=retry.job.id)
    assert succeeded.status == "succeeded", succeeded.error
    assert (await scripts_repo.get_by_id(db_session, retry.script.id)).status == "draft"
    assert (await scripts_repo.get_by_id(db_session, first.script.id)).status == "failed"
    page = await jobs_repo.list_by_project(db_session, project.id)
    assert [j.kind for j in page.items].count("generate_script") == 2


# --- the read model: the same count after a refresh ---------------------------------------------


async def test_the_detail_reports_the_stored_word_count_and_the_limit(db_session, monkeypatch):
    owner, project, topic, claim = await _keyword_project(db_session)
    sections = {topic.id: [[_segment(_passage(0, 3), [str(claim.id)])]]}
    enq, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)
    assert job.status == "succeeded", job.error

    for _ in range(2):  # a refresh gives the same figure
        detail = await scripts_service.assemble_script_detail(
            db_session, project_id=project.id, owner_id=owner.id, script_id=enq.script.id
        )
        assert detail.word_limit == LIMIT
        assert detail.word_count == await _stored_words(db_session, enq.script.id)
        assert detail.word_count == sum(
            count_words(item.segment.narration_text) for item in detail.segments
        )

    page = await scripts_service.list_scripts(db_session, project_id=project.id)
    counts = await scripts_service.script_word_counts(
        db_session, project_id=project.id, scripts=page.items
    )
    assert counts == {enq.script.id: detail.word_count}


async def test_the_detail_of_a_legacy_script_reports_its_real_count_not_a_cut_one(db_session):
    owner, project, topic, claim = await _keyword_project(db_session)
    script, _ = await _legacy_draft(db_session, owner, project, topic, words=937)

    detail = await scripts_service.assemble_script_detail(
        db_session, project_id=project.id, owner_id=owner.id, script_id=script.id
    )

    assert (detail.word_count, detail.word_limit) == (937, LIMIT)
    assert sum(count_words(item.segment.narration_text) for item in detail.segments) == 937


# --- the production default itself --------------------------------------------------------------


async def test_the_production_default_of_500_words_is_what_runs_when_nothing_overrides_it(
    db_session, monkeypatch, no_closing
):
    """No ``MAX_SCRIPT_WORDS`` in the environment at all (the suite's own override and this file's
    are removed): the setting's own default - what production runs - keeps the script within 500
    words, by whole passages."""
    monkeypatch.delenv("MAX_SCRIPT_WORDS", raising=False)
    monkeypatch.setenv("SCRIPT_FIT_TO_TARGET", "false")
    get_settings.cache_clear()
    assert get_settings().MAX_SCRIPT_WORDS == 500

    owner, project, topic, claim = await _keyword_project(db_session)
    passages = [_passage(i, 6) for i in range(8)]  # about 800 words
    written = [gk.LESSON_NOTICE, *passages]
    sections = {topic.id: [[_segment(text, [str(claim.id)]) for text in passages]]}

    enq, job, _ = await _generate(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    assert job.result["word_limit"]["limit"] == 500
    assert job.result["word_limit"]["words_before"] > 500
    texts = await _stored_texts(db_session, enq.script.id)
    assert 0 < count_script_words(texts) <= 500
    assert _is_subsequence(texts, written)
    detail = await scripts_service.assemble_script_detail(
        db_session, project_id=project.id, owner_id=owner.id, script_id=enq.script.id
    )
    assert detail.word_limit == 500
    assert detail.word_count == count_script_words(texts) <= 500
