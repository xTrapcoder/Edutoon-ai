"""A script is never longer than the longest video that can be made (``domain.script_ceiling``)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from edutoon.domain.script_ceiling import (
    PassageCost,
    speech_units,
    spoken_ms_lower_bound,
    spoken_ms_upper_bound,
    trim_to_ceiling,
)
from edutoon.services import scripts as scripts_service
from tests.test_services_scripts import _mock_llm, _project_with_topics, _segment

pytestmark = pytest.mark.provider_mocked


def _p(
    section: str,
    ms: int,
    *explains: str,
    removable: bool = True,
    defines: tuple[str, ...] = (),
) -> PassageCost:
    return PassageCost(
        section=section,
        duration_ms=ms,
        explains=frozenset(explains),
        removable=removable,
        defines=frozenset(defines),
    )


def test_a_script_within_the_ceiling_is_left_alone():
    trim = trim_to_ceiling([_p("a", 100, "A"), _p("b", 100, "B")], 300)
    assert trim.removed == () and trim.within_ceiling and trim.total_ms == 200


def test_the_cut_comes_from_the_longest_section_last_passage_first():
    passages = [
        _p("a", 100, "A"),
        _p("a", 100, "A"),
        _p("a", 100, "A"),
        _p("b", 100, "B"),
        _p("b", 100, "B"),
        _p("closing", 20),
    ]
    trim = trim_to_ceiling(passages, 400)
    assert trim.removed == (2, 4)  # a's last, then b's last (both sections now 200)
    assert trim.within_ceiling and trim.total_ms == 320


def test_no_topic_loses_its_last_explanation_and_the_closing_and_notice_stay():
    passages = [
        _p("intro", 50, removable=False),  # the general-knowledge notice
        _p("a", 300, "A"),
        _p("b", 300, "B"),
        _p("closing", 20),
    ]
    trim = trim_to_ceiling(passages, 100)
    assert trim.removed == ()
    assert not trim.within_ceiling  # reported, never solved by dropping a topic


def test_a_passage_explaining_two_topics_goes_only_if_both_are_explained_elsewhere():
    passages = [_p("a", 200, "A", "B"), _p("a", 100, "A"), _p("b", 100, "B"), _p("end", 10)]
    trim = trim_to_ceiling(passages, 250)
    assert 0 not in trim.removed or {1, 2} <= set(trim.kept)


async def test_a_script_far_over_a_ten_minute_target_is_trimmed_under_the_ceiling(
    db_session, monkeypatch
):
    """The stand-in writer answers every section with three long passages - far more than ten
    minutes in all. The script is cut, by whole passages, to the ceiling less its headroom; every
    topic keeps an explanation."""
    specs = [(f"Topic {n}", [f"Fact {n} is stated here.", f"Another fact {n}."]) for n in range(4)]
    owner, project, topics, claims_by_topic = await _project_with_topics(
        db_session, specs, target_duration_ms=600_000
    )
    long_text = " ".join(["word"] * 130)  # about a minute each at 135 words a minute
    sections = {
        topic.id: [
            [
                _segment(
                    f"Fact {n} is stated here. {long_text}", [str(claims_by_topic[topic.id][0].id)]
                ),
                _segment(f"Another fact {n}. {long_text}", [str(claims_by_topic[topic.id][1].id)]),
                _segment(
                    f"Fact {n} is stated here again. {long_text}",
                    [str(claims_by_topic[topic.id][0].id)],
                ),
            ]
        ]
        for n, topic in enumerate(topics)
    }
    monkeypatch.setenv("MAX_SCRIPT_CORRECTION_ATTEMPTS", "0")
    monkeypatch.setenv("SCRIPT_SUPPORT_CHECK_ENABLED", "false")
    from edutoon.core.config import get_settings

    get_settings.cache_clear()
    try:
        enq = await scripts_service.enqueue_script_generation(
            db_session, project_id=project.id, owner_id=owner.id, idempotency_key="ceiling"
        )
        llm, _, _ = _mock_llm(monkeypatch, sections_by_topic=sections)
        job = await scripts_service.run_generate_script_job(db_session, llm, job_id=enq.job.id)
    finally:
        get_settings.cache_clear()

    assert job.status == "succeeded", job.error
    assert job.result["first_pass_estimated_ms"] > 600_000
    assert job.result["estimated_duration_ms"] <= job.result["ceiling_ms"] == 570_000
    assert job.result["within_ceiling"] is True
    assert job.result["ceiling_trims"]
    from edutoon.repositories import scripts as scripts_repo

    segments = await scripts_repo.list_segments(
        db_session, project_id=project.id, script_id=enq.script.id
    )
    assert {s.topic_id for s in segments} >= {topic.id for topic in topics}


def test_a_topics_only_definition_is_never_cut():
    # The latest passage of the longest section would go first, but it is A's only definition.
    passages = [
        _p("a", 100, "A"),
        _p("a", 100, "A"),
        _p("a", 100, "A", defines=("A",)),
        _p("end", 10),
    ]
    trim = trim_to_ceiling(passages, 150)
    assert 2 in trim.kept
    assert trim.removed == (1, 0) or set(trim.removed) <= {0, 1}


# --- fitting a script to its target ---------------------------------------------------------------


async def _generate(db_session, monkeypatch, specs, sections_for, target_ms):
    owner, project, topics, claims_by_topic = await _project_with_topics(
        db_session, specs, target_duration_ms=target_ms
    )
    monkeypatch.setenv("MAX_SCRIPT_CORRECTION_ATTEMPTS", "0")
    monkeypatch.setenv("SCRIPT_SUPPORT_CHECK_ENABLED", "false")
    from edutoon.core.config import get_settings

    get_settings.cache_clear()
    try:
        enq = await scripts_service.enqueue_script_generation(
            db_session, project_id=project.id, owner_id=owner.id, idempotency_key="fit"
        )
        llm, _, _ = _mock_llm(monkeypatch, sections_by_topic=sections_for(topics, claims_by_topic))
        job = await scripts_service.run_generate_script_job(db_session, llm, job_id=enq.job.id)
    finally:
        get_settings.cache_clear()
    from edutoon.repositories import scripts as scripts_repo

    segments = await scripts_repo.list_segments(
        db_session, project_id=project.id, script_id=enq.script.id
    )
    return job, topics, segments


async def test_a_script_well_over_a_two_minute_target_is_fitted_to_it(db_session, monkeypatch):
    """Regression (2026-10-28): 2-minute lessons came out at 151 s and 172 s - the writer wrote
    more than asked and nothing brought it back. Now whole passages are left out until the script
    fits; every topic keeps its explanation and its definition."""
    specs = [
        (f"Topic {n}", [f"Topic {n} is a kind of thing.", f"Topic {n} fact two is here."])
        for n in range(3)
    ]
    filler = " ".join(["word"] * 60)  # about 27 s a passage at 135 words a minute

    def sections_for(topics, claims_by_topic):
        return {
            topic.id: [
                [
                    _segment(
                        f"Topic {n} is a kind of thing. {filler}",
                        [str(claims_by_topic[topic.id][0].id)],
                    ),
                    _segment(
                        f"Topic {n} fact two is here. {filler}",
                        [str(claims_by_topic[topic.id][1].id)],
                    ),
                    _segment(
                        f"Topic {n} fact two is here again. {filler}",
                        [str(claims_by_topic[topic.id][1].id)],
                    ),
                ]
            ]
            for n, topic in enumerate(topics)
        }

    job, topics, segments = await _generate(db_session, monkeypatch, specs, sections_for, 120_000)

    assert job.status == "succeeded", job.error
    fit = job.result["target_fit"]
    assert fit["topic_floor_ms"] == 23_000  # MIN_TOPIC_EXPLANATION_MS
    assert fit["floor_relaxed"] is False
    assert fit["before_ms"] > 200_000
    assert fit["after_ms"] <= 120_000
    assert fit["within_tolerance"] is True
    assert fit["removed"]
    assert job.result["estimated_duration_ms"] <= 120_000
    # Every topic still explained, and by its definition (its first claim).
    for n, topic in enumerate(topics):
        texts = [s.narration_text for s in segments if s.topic_id == topic.id]
        assert any(t.startswith(f"Topic {n} is a kind of thing.") for t in texts)


async def test_a_target_that_cannot_be_met_without_dropping_a_topic_is_reported(
    db_session, monkeypatch
):
    filler = " ".join(["word"] * 100)
    # Each topic's claim takes about 27 s to say, so each needs the full minimum (a topic whose
    # evidence is shorter costs only that much: domain.topic_selection).
    specs = [
        (f"Topic {n}", [f"Topic {n} fact is here. {' '.join(['word'] * 55)}"]) for n in range(3)
    ]

    def sections_for(topics, claims_by_topic):
        return {
            topic.id: [
                [
                    _segment(
                        f"Topic {n} fact is here. {filler}",
                        [str(claims_by_topic[topic.id][0].id)],
                    )
                ]
            ]
            for n, topic in enumerate(topics)
        }

    job, topics, segments = await _generate(db_session, monkeypatch, specs, sections_for, 60_000)

    assert job.status == "succeeded", job.error
    assert job.result["target_fit"]["within_tolerance"] is False
    # Only two topics can each have a real explanation in 60 s: the third is omitted and reported
    # (domain.topic_selection), and no kept topic loses its explanation to the fit.
    selection = job.result["topic_selection"]
    assert selection["selected"] == 2 and selection["omitted"] == ["Topic 2"]
    assert {s.topic_id for s in segments} >= {topics[0].id, topics[1].id}


# --- every topic keeps a meaningful share while a script is fitted (2026-10-29) ------------------
#
# Regression: fitting a 15-topic, 2-minute heart lesson from 184 s to 115 s left five topics with
# 3.1-4.6 s each - the cut always took the latest passage of the longest section, whatever it left
# a topic with.


def test_fitting_keeps_every_topic_at_the_floor_before_cutting_further():
    passages = [
        _p("a", 3_000, "A"),
        _p("a", 3_000, "A"),
        _p("a", 3_000, "A"),
        _p("b", 4_000, "B"),
        _p("b", 4_000, "B"),
        _p("end", 1_000),
    ]
    without_floor = trim_to_ceiling(passages, 14_000)
    assert without_floor.removed == (2, 4)  # B is left with 4 s

    with_floor = trim_to_ceiling(passages, 14_000, topic_floor_ms=5_000, relax_above_ms=16_100)
    assert with_floor.removed == (2,)  # A keeps 6 s, B keeps 8 s
    assert with_floor.total_ms == 15_000 <= 16_100
    assert with_floor.floor_relaxed is False


def test_the_floor_is_given_up_only_to_get_within_the_tolerance():
    passages = [_p("a", 4_000, "A"), _p("a", 4_000, "A"), _p("b", 6_000, "B"), _p("end", 1_000)]
    trim = trim_to_ceiling(passages, 10_000, topic_floor_ms=5_000, relax_above_ms=11_500)
    assert trim.removed == (1,)  # A drops to 4 s: nothing else could go, and 15 s > 11.5 s
    assert trim.total_ms == 11_000
    assert trim.floor_relaxed is True


def test_a_passage_counts_for_its_topics_by_the_claims_it_cites():
    # A passage citing two of A's claims and one of B's gives A two thirds of its time.
    shared = PassageCost(
        section="a",
        duration_ms=9_000,
        explains=frozenset({"A", "B"}),
        time_shares=(("A", 2 / 3), ("B", 1 / 3)),
    )
    passages = [_p("b", 4_000, "B"), shared, _p("a", 3_000, "A"), _p("end", 1_000)]
    # Removing the A-only passage leaves A 6 s (>= 5 s); removing B's own leaves B 3 s (< 5 s).
    trim = trim_to_ceiling(passages, 14_000, topic_floor_ms=5_000, relax_above_ms=16_000)
    assert trim.removed == (2,)


# --- the ceiling is checked against a calibrated estimate of real narration (2026-10-30) --------
#
# Regression: a technical project report's script was estimated at 543 s by words and narrated in
# 666 s; the render was refused at the 10-minute ceiling after narration and storyboard. The flat
# 12 characters a second that fixed it then over-estimated every script by 15-32%, so a 600 s target
# held about 100 s back. The estimates are now checked against every passage the production voice
# has really narrated (479 passages, 14 scripts; ``tests/data/measured_narration_2026-10-30.json``).

_MEASURED = json.loads(
    (Path(__file__).parent / "data" / "measured_narration_2026-10-30.json").read_text("utf-8")
)
_PAUSES = {
    "sentence_pause_ms": _MEASURED["sentence_pause_ms"],
    "end_pause_ms": _MEASURED["end_pause_ms"],
}


def _measured_scripts() -> list[tuple[str, list[tuple[int | None, int, str]]]]:
    return [
        (script["script"], [(t, ms, text) for t, ms, text in script["passages"]])
        for script in _MEASURED["scripts"]
    ]


def test_the_measurements_match_the_production_narration_settings():
    from edutoon.core.config import Settings

    defaults = Settings.model_fields
    assert _MEASURED["length_scale"] == defaults["PIPER_LENGTH_SCALE"].default
    assert _MEASURED["sentence_pause_ms"] == defaults["PIPER_SENTENCE_PAUSE_MS"].default
    assert _MEASURED["end_pause_ms"] == defaults["PIPER_SEGMENT_END_PAUSE_MS"].default
    assert _MEASURED["voice"] == defaults["PIPER_VOICE_EN_GB"].default
    assert len(_measured_scripts()) == 14


def test_the_cautious_estimate_of_every_measured_script_covers_what_the_voice_really_took():
    for script, passages in _measured_scripts():
        measured = sum(ms for _, ms, _ in passages)
        bound = sum(spoken_ms_upper_bound(text, **_PAUSES) for _, _, text in passages)
        assert bound >= measured * 1.03, script  # never under, with a margin


def test_the_cautious_estimate_does_not_hold_back_much_of_the_ceiling():
    # The flat 12 characters a second gave 1.15-1.32 times the narration.
    for script, passages in _measured_scripts():
        measured = sum(ms for _, ms, _ in passages)
        bound = sum(spoken_ms_upper_bound(text, **_PAUSES) for _, _, text in passages)
        assert bound <= measured * 1.15, script


def test_the_ten_minute_script_that_was_refused_is_now_caught_and_the_words_still_run_short():
    script, passages = max(_measured_scripts(), key=lambda s: sum(ms for _, ms, _ in s[1]))
    measured = sum(ms for _, ms, _ in passages)
    words = sum(round(len(text.split()) / 135 * 60_000) for _, _, text in passages)
    bound = sum(spoken_ms_upper_bound(text, **_PAUSES) for _, _, text in passages)
    assert measured > 600_000 > words  # 666 s narrated, 543 s by words
    assert bound > 600_000


def test_no_measured_topic_reaches_the_minimum_by_the_quick_estimate_before_it_really_does():
    checked = 0
    for script, passages in _measured_scripts():
        measured: dict[int, int] = {}
        quick: dict[int, int] = {}
        for topic, ms, text in passages:
            if topic is None:
                continue
            measured[topic] = measured.get(topic, 0) + ms
            quick[topic] = quick.get(topic, 0) + spoken_ms_lower_bound(text, **_PAUSES)
        for topic, ms in measured.items():
            if ms >= 15_000:
                checked += 1
                assert quick[topic] <= ms, (script, topic)
    assert checked >= 100


def test_abbreviations_and_figures_are_counted_as_they_are_spoken():
    # "NLP" is spelled out letter by letter; "50/30/20" is read as "fifty thirty twenty".
    assert speech_units("NLP") > 3 * speech_units("nlp")
    assert speech_units("50/30/20") > 3 * speech_units("ab/cd/ef")
    assert speech_units("APIs") == speech_units("API") + speech_units("s") * 13 // 4
    assert speech_units("  two   words ") == speech_units("two words")


def test_pauses_between_sentences_are_counted():
    one = spoken_ms_upper_bound("A short one.", sentence_pause_ms=400, end_pause_ms=600)
    two = spoken_ms_upper_bound(
        "A short one. A short one.", sentence_pause_ms=400, end_pause_ms=600
    )
    assert two - 2 * one + 600 >= 400  # the second sentence plus one pause between them


def test_technical_wording_predicts_a_slower_pace_than_plain_wording():
    from edutoon.domain.script_ceiling import pace_percent

    technical = [
        "Supabase is used for secure user authentication, database management, and real-time "
        "synchronization.",
        "OCR functionality integrates Tesseract.js for text extraction from legal documents.",
        "Supabase’s authentication APIs ensure secure user access.",
    ]
    plain = ["You should save a part of your income every month for the things you need."]
    assert pace_percent(technical, words_per_minute=135) >= 130
    assert pace_percent(plain, words_per_minute=135) == 100  # never below the words' own pace
    assert pace_percent([], words_per_minute=135) == 100


def test_a_topics_floor_is_counted_at_the_quick_estimate_when_one_is_given():
    # Each passage costs 10 s against the ceiling but counts only 8 s towards its topic's floor:
    # at 10 s the topic could give one up and keep 20 s; at 8 s it would keep 16 s, under 18 s.
    passages = [
        PassageCost(
            section="a", duration_ms=10_000, explains=frozenset({"a"}), floor_duration_ms=8_000
        )
        for _ in range(3)
    ] + [_p("z", 1_000)]
    counted_at_ceiling = [
        PassageCost(section="a", duration_ms=10_000, explains=frozenset({"a"})) for _ in range(3)
    ] + [_p("z", 1_000)]
    keep_floor = {"topic_floor_ms": 18_000, "relax_above_ms": 40_000}
    assert trim_to_ceiling(counted_at_ceiling, 25_000, **keep_floor).removed == (2,)
    assert trim_to_ceiling(passages, 25_000, **keep_floor).removed == ()
