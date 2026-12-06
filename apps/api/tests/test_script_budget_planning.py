"""Planning a lesson inside its 500-word budget, end to end through the generation service
(``domain.script_budget``), and the coverage report read back from what was stored.

Owner's audit, 2026-11-06: planning used to ignore the word limit, so an 8-minute target asked the
writer for about 1,080 words and the final cut threw most of them - and the closing - away. These
tests drive the real service against the test database with a stand-in writer (no provider is
called). Every figure is read back from the database: the stored words, the stored passages, and the
coverage report assembled from them.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from edutoon.core.config import get_settings
from edutoon.domain.script_closing import has_closing
from edutoon.domain.script_words import count_script_words, count_words
from edutoon.repositories import scripts as scripts_repo
from edutoon.services import scripts as scripts_service
from edutoon.services import topic_coverage as coverage_service
from tests.test_script_word_limit import _keep_repeated_sentences, _words
from tests.test_services_scripts import _mock_llm, _project_with_topics, _segment

pytestmark = pytest.mark.provider_mocked

LIMIT = 500

SUBJECTS = [
    "granite", "basalt", "marble", "slate", "quartz", "feldspar", "mica", "gypsum", "talc",
    "calcite", "pyrite", "garnet", "topaz", "opal", "jade", "coal", "limestone", "sandstone",
    "obsidian", "pumice", "chalk", "flint", "shale", "gneiss", "schist", "dolomite", "bauxite",
    "magnetite", "hematite", "graphite",
]  # fmt: skip


# Three words per topic that no other topic shares, so no fact is mistaken for another topic's.
ORIGINS = [
    "volcanoes", "glaciers", "rivers", "oceans", "deserts", "swamps", "caves", "geysers", "tides",
    "storms", "quakes", "lagoons", "canyons", "fjords", "dunes", "reefs", "valleys", "plateaus",
    "islands", "springs", "marshes", "deltas", "cliffs", "basins", "ridges", "craters", "meadows",
    "forests", "tundras", "prairies",
]  # fmt: skip
TRAITS = [
    "glossy", "brittle", "dense", "porous", "soft", "waxy", "greasy", "silky", "gritty", "flaky",
    "bright", "dull", "heavy", "light", "smooth", "rough", "cloudy", "clear", "banded", "speckled",
    "metallic", "pearly", "earthy", "fibrous", "layered", "crystalline", "glassy", "chalky",
    "slippery", "stringy",
]  # fmt: skip
USES = [
    "bridges", "pencils", "statues", "roofs", "paints", "jewellery", "fertiliser", "cement",
    "tiles", "lenses", "magnets", "medicine", "toothpaste", "fuel", "glass", "pavements", "walls",
    "tools", "dyes", "blades", "ceramics", "wiring", "polish", "mortar", "weights", "mirrors",
    "bricks", "plaster", "coins", "needles",
]  # fmt: skip


def _claims_for(subject: str) -> list[str]:
    i = SUBJECTS.index(subject)
    return [
        f"The mineral {subject} often forms near {ORIGINS[i]} inside the ground.",
        f"A sample of {subject} usually feels {TRAITS[i]} when it is held.",
    ]


def _passages_for(subject: str) -> list[str]:
    """Two plain passages, one per claim of the topic, each saying its claim and little else."""
    first, second = _claims_for(subject)
    return [
        f"{first} Put plainly, {first[0].lower() + first[1:]}",
        f"{second} Put plainly, {second[0].lower() + second[1:]}",
    ]


@pytest.fixture(autouse=True)
def _the_real_limit(monkeypatch):
    monkeypatch.setenv("MAX_SCRIPT_WORDS", str(LIMIT))
    monkeypatch.setenv("MAX_SCRIPT_CORRECTION_ATTEMPTS", "0")
    # The suite switches the fixed closing off; production has it on, and the budget reserves it.
    monkeypatch.setenv("SCRIPT_FIXED_CLOSING", "true")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


async def _lesson(db_session, count: int, *, target_ms: int = 480_000):
    owner, project, topics, claims_by_topic = await _project_with_topics(
        db_session,
        [(f"Mineral {SUBJECTS[i]}", _claims_for(SUBJECTS[i])) for i in range(count)],
        target_duration_ms=target_ms,
        # The word limit belongs to Keywords Mode (source_type "topic") only.
        source_type="topic",
    )
    sections = {}
    for index, topic in enumerate(topics):
        claims = claims_by_topic[topic.id]
        texts = _passages_for(SUBJECTS[index])
        sections[topic.id] = [
            [_segment(texts[0], [str(claims[0].id)]), _segment(texts[1], [str(claims[1].id)])]
        ]
    return owner, project, topics, sections


async def _run(db_session, monkeypatch, owner, project, sections, *, key="k-1"):
    enq = await scripts_service.enqueue_script_generation(
        db_session, project_id=project.id, owner_id=owner.id, idempotency_key=key
    )
    llm, _outline, section = _mock_llm(monkeypatch, sections_by_topic=sections)
    job = await scripts_service.run_generate_script_job(db_session, llm, job_id=enq.job.id)
    return enq, job, section


def _first_calls(section) -> list:
    """The writer's first call for each topic (a rewrite after a rejected draft is a repeat)."""
    seen: set = set()
    firsts = []
    for call in section.call_args_list:
        topic_id = call.args[1].topic_id
        if topic_id not in seen:
            seen.add(topic_id)
            firsts.append(call)
    return firsts


def _requested_ms(section) -> int:
    """The narration length the writer was first asked for, summed over topics."""
    return sum(call.kwargs["duration_ms"] for call in _first_calls(section))


async def test_many_topics_are_planned_inside_500_words_with_a_closing(db_session, monkeypatch):
    owner, project, topics, sections = await _lesson(db_session, 30)

    enq, job, _ = await _run(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    stored = await scripts_repo.list_segments(
        db_session, project_id=project.id, script_id=enq.script.id
    )
    texts = [segment.narration_text for segment in stored]
    words = count_script_words(texts)
    assert 0 < words <= LIMIT
    # The plan made the choice: the last-resort cut (first N words) had nothing to do.
    report = job.result["word_limit"]
    assert report["hard_cut"] is False and report["closing_removed"] is False
    assert report["topics_cut_ids"] == []
    # A real closing, inside the budget, as the last passage.
    assert has_closing(texts[-1]) and report["conclusion_present"] is True
    assert texts[-1].endswith(".")
    # Selection says why topics are out, and in terms of the word limit.
    selection = job.result["topic_selection"]
    assert selection["word_limited"] is True
    assert 0 < selection["selected"] < selection["accepted"] == 30
    assert len(selection["omitted"]) == 30 - selection["selected"]
    # Every selected topic got its own narration; no omitted topic got any heading at all.
    filed = {segment.topic_id for segment in stored[:-1]}
    selected_ids = {t.id for t in topics} - {
        t.id for t in topics if t.title in selection["omitted"]
    }
    assert filed == selected_ids
    # The job's figure is the stored figure.
    assert job.result["word_count"] == words


async def test_coverage_is_read_from_the_stored_script_and_names_the_word_limit(
    db_session, monkeypatch
):
    owner, project, topics, sections = await _lesson(db_session, 30)
    enq, job, _ = await _run(db_session, monkeypatch, owner, project, sections)
    assert job.status == "succeeded", job.error

    coverage = await coverage_service.get_script_coverage(
        db_session, project_id=project.id, owner_id=owner.id, script_id=enq.script.id
    )

    selection = job.result["topic_selection"]
    omitted_titles = set(selection["omitted"])
    by_title = {topic.title: topic for topic in coverage.report.topics}
    # Omitted topics are reported as omitted - never "missing", never "covered" - with the reason.
    for title in omitted_titles:
        found = by_title[title]
        assert found.coverage == "omitted", title
        assert any("500-word limit" in reason for reason in found.reasons), found.reasons
        assert found.segment_indexes == ()
    assert coverage.report.counts["omitted"] == len(omitted_titles)
    assert coverage.report.counts["missing"] == 0
    # Selected topics are covered because narration exists for them, not because they are named.
    selected = [t for t in coverage.report.topics if t.title not in omitted_titles]
    assert selected and all(t.coverage in ("full", "concise", "insufficient") for t in selected)
    assert all(t.narration_ms > 0 and t.claims_narrated > 0 for t in selected)
    # A topic is only called covered when real narration exists for it (a few seconds is not).
    assert all(t.narration_ms >= 5_000 for t in selected if t.coverage in ("full", "concise"))
    counts = coverage.report.counts
    assert counts["full"] + counts["concise"] + counts["insufficient"] == len(selected)
    # The numbers the screen shows are the stored script's.
    assert coverage.word_count == await _stored_words(db_session, enq.script.id)
    assert coverage.word_limit == LIMIT
    assert coverage.conclusion_present is True
    assert coverage.word_limit_truncated is job.result["word_limit"]["truncated"]
    assert {
        t.title for t in coverage.report.topics if t.topic_id in coverage.word_limit_topic_ids
    } == (omitted_titles)
    assert coverage.concise_coverage is True  # judged on the stored report, not the plan's flag


async def _stored_words(db_session, script_id) -> int:
    return count_script_words(await scripts_repo.narration_texts(db_session, script_id=script_id))


async def test_a_topic_that_loses_all_its_narration_to_the_cut_is_omitted_not_missing(
    db_session, monkeypatch
):
    """The last-resort cut (first 500 words) removes later topics entirely when whole-passage
    trimming cannot (each topic's only explanation is protected). The coverage report must say so,
    from the stored text: omitted, with the word limit as the reason - not 'nothing is about it'."""
    _keep_repeated_sentences(monkeypatch)  # the long passages below repeat their two claims
    owner, project, topics, sections = await _lesson(db_session, 6, target_ms=480_000)
    # Make every topic's one passage long, so six of them cannot fit 500 words and none can be
    # trimmed away by whole passages: only the first-N-words cut can bring the script within.
    claims = {}
    for index, topic in enumerate(topics):
        claims[topic.id] = tuple(_claims_for(SUBJECTS[index]))
    big = {}
    for topic in topics:
        first, second = claims[topic.id]
        body = " ".join([first, second] * 8)  # about 150 words, one passage
        record = sections[topic.id][0][0]
        big[topic.id] = [[replace(record, narration_text=body)]]

    enq, job, _ = await _run(db_session, monkeypatch, owner, project, big)

    assert job.status == "succeeded", job.error
    words = await _stored_words(db_session, enq.script.id)
    assert words <= LIMIT
    cut = job.result["word_limit"]["topics_cut"]
    assert cut and job.result["word_limit"]["hard_cut"] is True  # the cut really ran
    coverage = await coverage_service.get_script_coverage(
        db_session, project_id=project.id, owner_id=owner.id, script_id=enq.script.id
    )
    by_title = {topic.title: topic for topic in coverage.report.topics}
    for title in cut:
        assert by_title[title].coverage == "omitted", (title, by_title[title].reasons)
        assert any("500-word limit" in reason for reason in by_title[title].reasons)
    assert coverage.report.counts["missing"] == 0
    # What survives is judged on its own text.
    assert (
        count_words(
            " ".join(
                _words(
                    [
                        s.narration_text
                        for s in await scripts_repo.list_segments(
                            db_session, project_id=project.id, script_id=enq.script.id
                        )
                    ]
                )
            )
        )
        == words
    )


async def test_planning_inside_the_budget_asks_the_writer_for_fewer_words(
    db_session, monkeypatch, capsys
):
    """Efficiency: the same 30 topics and 8-minute target, planned the old way (the limit out of the
    way: the plan then follows the target) and the new way (inside 500 words). The writer is asked
    for far less, in fewer calls - and what it is asked for is kept."""
    owner, project, topics, sections = await _lesson(db_session, 30)

    monkeypatch.setenv("MAX_SCRIPT_WORDS", "100000")  # the plan follows the 8-minute target
    get_settings.cache_clear()
    _, old_job, old_section = await _run(
        db_session, monkeypatch, owner, project, sections, key="old"
    )
    assert old_job.status == "succeeded", old_job.error
    old_requested = _requested_ms(old_section)

    monkeypatch.setenv("MAX_SCRIPT_WORDS", str(LIMIT))
    get_settings.cache_clear()
    _, new_job, new_section = await _run(
        db_session, monkeypatch, owner, project, sections, key="new"
    )
    assert new_job.status == "succeeded", new_job.error
    new_requested = _requested_ms(new_section)

    wpm = get_settings().SCRIPT_WORDS_PER_MINUTE
    old_words, new_words = old_requested * wpm // 60_000, new_requested * wpm // 60_000
    print(
        f"EFFICIENCY old: requested~{old_words} words in {len(_first_calls(old_section))} "
        f"section calls, saved {old_job.result['word_count']}; new: requested~{new_words} words "
        f"in {len(_first_calls(new_section))} section calls, saved {new_job.result['word_count']}"
    )
    assert new_requested < old_requested
    assert len(_first_calls(new_section)) < len(_first_calls(old_section))
    # What the new plan asks for is, to within a section's rounding, what the limit allows.
    assert new_words <= LIMIT * 1.1
    assert new_job.result["word_count"] <= LIMIT


async def test_one_important_topic_gets_the_whole_body_and_a_closing(db_session, monkeypatch):
    owner, project, topics, sections = await _lesson(db_session, 1)

    enq, job, _ = await _run(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    texts = await scripts_repo.narration_texts(db_session, script_id=enq.script.id)
    assert has_closing(texts[-1])
    assert count_script_words(texts) <= LIMIT
    assert job.result["topic_selection"]["omitted"] == []
    assert job.result["word_limit"]["conclusion_present"] is True


async def test_a_short_target_is_planned_as_asked_and_is_not_word_limited(db_session, monkeypatch):
    owner, project, topics, sections = await _lesson(db_session, 3, target_ms=120_000)

    _, job, _ = await _run(db_session, monkeypatch, owner, project, sections)

    assert job.status == "succeeded", job.error
    assert job.result["word_limit"]["word_limited"] is False
    assert job.result["word_limit"]["planned_target_ms"] == 120_000
    assert job.result["topic_selection"]["word_limited"] is False


async def test_the_api_response_carries_the_numbers_the_screen_shows(db_session, monkeypatch):
    """What the UI shows (``N of 500 words``, the conclusion, topics covered and omitted and why) is
    the stored script's, read back through the response model - the same after a refresh."""
    from edutoon.api.schemas.scripts import ScriptCoverageResponse

    owner, project, topics, sections = await _lesson(db_session, 30)
    enq, job, _ = await _run(db_session, monkeypatch, owner, project, sections)
    assert job.status == "succeeded", job.error

    bodies = []
    for _ in range(2):  # a refresh gives the same figures
        coverage = await coverage_service.get_script_coverage(
            db_session, project_id=project.id, owner_id=owner.id, script_id=enq.script.id
        )
        bodies.append(ScriptCoverageResponse.from_coverage(coverage).model_dump(mode="json"))
    assert bodies[0] == bodies[1]
    body = bodies[0]

    stored = await _stored_words(db_session, enq.script.id)
    assert (body["word_count"], body["word_limit"], body["over_word_limit"]) == (stored, 500, False)
    assert body["conclusion_present"] is True
    omitted = job.result["topic_selection"]["omitted"]
    assert body["topics_omitted"] == len(omitted) > 0
    assert sorted(body["topics_omitted_for_word_limit"]) == sorted(omitted)
    counts = body["counts"]
    assert body["topics_covered"] == counts["full"] + counts["concise"]
    assert body["topics_covered"] + body["topics_omitted"] <= 30
