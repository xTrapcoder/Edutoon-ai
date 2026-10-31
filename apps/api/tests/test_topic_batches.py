"""Reading a whole document for topics part by part (``domain.topic_batches``) - pure rules."""

from __future__ import annotations

import pytest

from edutoon.domain.topic import SourcePassage, TopicDraft, TopicNodeDraft, TopicSeed
from edutoon.domain.topic_batches import (
    draft_from_json,
    draft_to_json,
    is_front_matter,
    merge_window_drafts,
    plan_windows,
    title_key,
)


def _chunks(lengths: list[int]) -> list[SourcePassage]:
    return [
        SourcePassage(chunk_id=f"c{i}", text=("w " * length)[:length], page_from=i + 1)
        for i, length in enumerate(lengths)
    ]


def _node(ref: str, title: str, **kw: object) -> TopicNodeDraft:
    return TopicNodeDraft(ref=ref, title=title, **kw)  # type: ignore[arg-type]


# --- planning ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "lengths",
    [[100] * 10, [950, 30, 950], [2500], [10, 3000, 10, 999, 1000], [1] * 500, [1000] * 61],
)
def test_every_character_is_read_exactly_once_and_no_window_exceeds_the_budget(lengths):
    chunks = _chunks(lengths)
    plan = plan_windows(chunks, [], budget_chars=1000, max_seeds_per_window=25)

    assert plan.chars_used == plan.chars_total == sum(lengths)
    assert all(window.chars <= 1000 for window in plan.windows)
    order = [p.chunk_id for window in plan.windows for p in window.passages]
    assert order == sorted(order, key=lambda cid: int(cid[1:]))  # reading order kept
    assert plan.chunks_used == len(chunks)
    for window in plan.windows:
        ids = [p.chunk_id for p in window.passages]
        assert len(ids) == len(set(ids))  # a chunk is shown at most once per call


def test_a_chunk_longer_than_a_window_is_split_across_consecutive_windows():
    plan = plan_windows(_chunks([2500]), [], budget_chars=1000, max_seeds_per_window=25)

    assert plan.chunks_split == 1
    assert len(plan.windows) == 3
    assert all(p.excerpt for window in plan.windows for p in window.passages)


def test_the_plan_is_deterministic():
    chunks = _chunks([300, 800, 120, 999, 40])
    first = plan_windows(chunks, [], budget_chars=1000, max_seeds_per_window=25)
    second = plan_windows(chunks, [], budget_chars=1000, max_seeds_per_window=25)
    assert [w.fingerprint for w in first.windows] == [w.fingerprint for w in second.windows]


def test_keywords_only_are_batched():
    seeds = [TopicSeed(ref=f"s{i}", title=f"K{i}", position=i) for i in range(60)]
    plan = plan_windows([], seeds, budget_chars=1000, max_seeds_per_window=25)

    assert plan.seed_placement == "batched"
    assert [len(w.seeds) for w in plan.windows] == [25, 25, 10]


def test_few_keywords_go_to_every_window_and_many_are_matched_after_merging():
    seeds = [TopicSeed(ref=f"s{i}", title=f"K{i}", position=i) for i in range(3)]
    few = plan_windows(_chunks([900, 900]), seeds, budget_chars=1000, max_seeds_per_window=25)
    many = plan_windows(_chunks([900, 900]), seeds, budget_chars=1000, max_seeds_per_window=2)

    assert few.seed_placement == "every_window"
    assert all(len(w.seeds) == 3 for w in few.windows)
    assert many.seed_placement == "matched_after_merge"
    assert all(w.seeds == () for w in many.windows)


def test_a_fingerprint_changes_with_the_text_it_shows():
    a = plan_windows(_chunks([100]), [], budget_chars=1000, max_seeds_per_window=25)
    b = plan_windows(
        [SourcePassage(chunk_id="c0", text="different text", page_from=1)],
        [],
        budget_chars=1000,
        max_seeds_per_window=25,
    )
    assert a.windows[0].fingerprint != b.windows[0].fingerprint


# --- titles -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("Chapter 2: The Risks of Investing", "risk of investing"),
        ("2.1 Portfolio Management Services", "Portfolio management service"),
        ("Unit 3 - Taxation in PMS", "taxation in PMS"),
    ],
)
def test_the_same_topic_titled_two_ways_shares_a_key(a, b):
    assert title_key(a) == title_key(b)


def test_titles_that_differ_in_a_content_word_never_share_a_key():
    assert title_key("Equity risk") != title_key("Debt risk")


@pytest.mark.parametrize(
    "title", ["Acknowledgements", "Table of Contents", "Preface", "About this Workbook", "Index"]
)
def test_front_matter_is_recognised(title):
    assert is_front_matter(title)


@pytest.mark.parametrize(
    "title", ["Index funds", "Contents of a prospectus", "Risk", "Preface to risk"]
)
def test_a_subject_that_merely_contains_a_front_matter_word_is_not_front_matter(title):
    assert not is_front_matter(title)


# --- merging ----------------------------------------------------------------------------------


def test_refs_are_namespaced_so_two_windows_t1_never_collide():
    merged = merge_window_drafts(
        [
            (0, TopicDraft((_node("t1", "Alpha"),))),
            (1, TopicDraft((_node("t1", "Beta"),))),
        ]
    )
    assert [n.ref for n in merged.draft.nodes] == ["w0:t1", "w1:t1"]


def test_the_same_topic_from_two_windows_is_merged_with_the_union_of_its_evidence():
    merged = merge_window_drafts(
        [
            (0, TopicDraft((_node("t1", "Risk", evidence_chunk_ids=("c0",), keywords=("a",)),))),
            (
                1,
                TopicDraft(
                    (
                        _node("t1", "Risks", evidence_chunk_ids=("c1",), keywords=("b",)),
                        _node("t2", "Market risk", parent_ref="t1", evidence_chunk_ids=("c1",)),
                    )
                ),
            ),
        ]
    )
    nodes = {n.title: n for n in merged.draft.nodes}
    assert set(nodes) == {"Risk", "Market risk"}
    assert nodes["Risk"].evidence_chunk_ids == ("c0", "c1")
    assert nodes["Risk"].keywords == ("a", "b")
    assert nodes["Market risk"].parent_ref == nodes["Risk"].ref  # the copy's child moved over
    assert merged.duplicates_merged == 1


def test_a_model_topic_named_like_a_keyword_is_that_keyword():
    seeds = [TopicSeed(ref="seed-1", title="Taxation", position=0)]
    merged = merge_window_drafts(
        [(0, TopicDraft((_node("t1", "taxation", evidence_chunk_ids=("c0",)),)))], seeds=seeds
    )
    assert merged.draft.nodes[0].seed_ref == "seed-1"


def test_front_matter_is_set_aside_and_its_subtopics_move_up():
    merged = merge_window_drafts(
        [
            (
                0,
                TopicDraft(
                    (
                        _node("t1", "Preface", evidence_chunk_ids=("c0",)),
                        _node("t2", "How to use", parent_ref="t1", evidence_chunk_ids=("c0",)),
                    )
                ),
            )
        ]
    )
    assert [n.title for n in merged.draft.nodes] == ["How to use"]
    assert merged.draft.nodes[0].parent_ref is None
    assert merged.front_matter == ("Preface",)


def test_a_keyword_is_never_set_aside_even_if_it_reads_like_front_matter():
    seeds = [TopicSeed(ref="s", title="Index", position=0)]
    merged = merge_window_drafts(
        [(0, TopicDraft((_node("t1", "Index", seed_ref="s"),)))], seeds=seeds
    )
    assert [n.title for n in merged.draft.nodes] == ["Index"]
    assert merged.front_matter == ()


def test_a_parent_the_answer_does_not_contain_is_repaired_to_a_root():
    merged = merge_window_drafts([(0, TopicDraft((_node("t1", "Orphan", parent_ref="ghost"),)))])
    assert merged.draft.nodes[0].parent_ref is None
    assert merged.parents_repaired == 1


def test_a_cycle_is_broken():
    merged = merge_window_drafts(
        [(0, TopicDraft((_node("a", "A", parent_ref="b"), _node("b", "B", parent_ref="a"))))]
    )
    parents = {n.title: n.parent_ref for n in merged.draft.nodes}
    assert parents == {"A": None, "B": "w0:a"}


def test_many_keywords_take_the_evidence_of_topics_that_name_them():
    seeds = [TopicSeed(ref="s", title="Taxation", position=0)]
    merged = merge_window_drafts(
        [(0, TopicDraft((_node("t1", "Taxation of capital gains", evidence_chunk_ids=("c4",)),)))],
        seeds=seeds,
        match_seeds=True,
    )
    holder = next(n for n in merged.draft.nodes if n.seed_ref == "s")
    assert holder.evidence_chunk_ids == ("c4",)
    assert merged.seeds_matched == 1


def test_a_checkpoint_round_trips_and_garbage_is_ignored():
    draft = TopicDraft(
        (_node("t1", "A", summary="s", keywords=("k",), evidence_chunk_ids=("c",), seed_ref="x"),)
    )
    assert draft_from_json(draft_to_json(draft)) == draft
    assert draft_from_json("nonsense") is None
    assert draft_from_json([{"ref": 1}]) is None


def test_the_pieces_of_a_split_chunk_put_back_together_are_the_chunk():
    text = "The quick brown fox jumps over the lazy dog. " * 60
    plan = plan_windows(
        [SourcePassage(chunk_id="c0", text=text)], [], budget_chars=500, max_seeds_per_window=25
    )
    assert "".join(p.text for w in plan.windows for p in w.passages) == text


def test_a_headings_own_acronym_does_not_make_it_a_different_topic():
    """Regression (2026-10-29, fresh mutual-funds PDF + keywords): the user's keyword "Systematic
    investment plan" and the document's heading "Systematic investment plan (SIP)" became two
    topics, so the subject could be taught twice."""
    from edutoon.domain.topic_batches import title_key

    assert title_key("Systematic investment plan (SIP)") == title_key("Systematic investment plan")
    assert title_key("Net asset value (NAV)") == title_key("Net Asset Value")
    # Bracketed text that is not the heading's own acronym still tells topics apart.
    assert title_key("Types of funds (equity)") != title_key("Types of funds")
    assert title_key("Risk (SIP)") != title_key("Risk")
