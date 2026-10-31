"""Blocker A: a topic's coverage is what the script teaches about it, never where a statement was
filed or what it was extracted for.

The three cases are the ones the owner's review found, each with the real sentences of that run
(2026-10-31, mutual-funds and credit-and-loans guides):

1. **Credit Score** - two statements about loan applications and loan types, extracted for and
   narrated under "Credit Score", were counted as its coverage (``concise``).
2. **Net Asset Value** - the definition of NAV was narrated under "What is a Mutual Fund" while the
   report listed NAV as ``omitted``.
3. **Hybrid funds** - one statement about hybrid funds was narrated three times under other
   headings while the report listed Hybrid funds as ``omitted``.
"""

from __future__ import annotations

from uuid import UUID, uuid4

from edutoon.domain.topic_coverage import CoverageSegment, InventoryTopic, assess_coverage


def _topic(title: str, *, parent: UUID | None = None, summary: str = "") -> InventoryTopic:
    return InventoryTopic(
        id=uuid4(),
        title=title,
        parent_id=parent,
        depth=0 if parent is None else 1,
        status="accepted",
        origin="source",
        summary=summary,
    )


def _segment(index: int, topic: InventoryTopic, claims: tuple[UUID, ...], ms: int, text: str = ""):
    return CoverageSegment(
        id=uuid4(),
        index=index,
        topic_id=topic.id,
        claim_ids=claims,
        duration_ms=ms,
        measured=True,
        scene_count=1,
        rendered=False,
        narration_text=text,
    )


def test_credit_score_is_not_covered_by_statements_about_loan_applications_and_loan_types():
    """Instance 1. Every statement was extracted for "Credit Score" and narrated under it; none is
    about it."""
    guide = _topic("Credit and Loans: A Short Guide")
    application = _topic("Loan Application Process", parent=guide.id)
    loan_types = _topic("Types of Loans", parent=guide.id)
    credit = _topic("Credit Score", parent=guide.id)
    apply_claim, types_claim, own_claim = uuid4(), uuid4(), uuid4()
    texts = {
        apply_claim: "Loan applications involve personal and income details, identity checks, "
        "credit report review, and decision-making.",
        types_claim: "Types of loans include home loans, personal loans, and education loans.",
        own_claim: "A loan application follows a fixed order, ending in an approval decision.",
    }
    report = assess_coverage(
        inventory=[guide, application, loan_types, credit],
        lesson_topic_ids=[guide.id, application.id, loan_types.id, credit.id],
        topic_claims={credit.id: [apply_claim, types_claim], application.id: [own_claim]},
        claim_texts=texts,
        claim_extracted_for={
            apply_claim: credit.id,
            types_claim: credit.id,
            own_claim: application.id,
        },
        segments=[
            _segment(0, application, (own_claim,), 12_000),
            _segment(1, credit, (apply_claim,), 9_000),
            _segment(2, credit, (types_claim,), 8_000),
        ],
        rendered_output=False,
        lesson_title="Credit and Loans: A Short Guide",
    )

    by_title = {t.title: t for t in report.topics}
    assert by_title["Credit Score"].coverage == "insufficient"
    assert by_title["Credit Score"].claims_narrated == 0
    assert by_title["Credit Score"].off_topic_segment_indexes == (1, 2)
    assert by_title["Types of Loans"].claims_narrated == 1  # the statement belongs to it
    assert {o.segment_index for o in report.off_topic} == {1, 2}
    assert not report.complete
    # Nothing is invented for Credit Score: it is reported as not taught, not as covered.
    assert report.counts["insufficient"] == 1


def test_a_definition_narrated_under_another_heading_covers_the_topic_it_defines():
    """Instance 2. NAV is accepted, left out of the lesson's own sections to fit 120 s, and its
    definition is narrated, correctly sourced, under "What is a Mutual Fund"."""
    guide = _topic("A Beginner's Guide to Mutual Funds")
    what = _topic("What is a Mutual Fund", parent=guide.id)
    nav = _topic("Net Asset Value (NAV)", parent=what.id)
    pools, nav_claim = uuid4(), uuid4()
    texts = {
        pools: "A mutual fund pools money from many investors.",
        nav_claim: "Net asset value (NAV) is the value of one unit of the fund.",
    }
    report = assess_coverage(
        inventory=[guide, what, nav],
        lesson_topic_ids=[guide.id, what.id, nav.id],
        topic_claims={what.id: [pools, nav_claim]},
        claim_texts=texts,
        claim_extracted_for={pools: what.id, nav_claim: what.id},
        segments=[
            _segment(0, what, (pools,), 5_300),
            _segment(1, what, (nav_claim,), 5_300),
        ],
        rendered_output=False,
        omitted_topic_ids=[nav.id],
        lesson_title="A Beginner's Guide to Mutual Funds",
    )

    by_title = {t.title: t for t in report.topics}
    covered = by_title["Net Asset Value (NAV)"]
    assert covered.coverage == "concise"  # never more: it has no section of its own
    assert covered.claims_narrated == 1
    assert covered.segment_indexes == (1,)  # the provenance: which passage says it
    assert covered.narration_ms == 5_300
    joined = " ".join(covered.reasons)
    assert "No section of its own" in joined and "passage 2" in joined
    assert "'What is a Mutual Fund'" in joined
    assert report.counts["omitted"] == 0
    # Its parent is explained through it (a section on the fund narrates what is true of NAV).
    assert by_title["What is a Mutual Fund"].claims_narrated == 2
    assert "Explained through 1 statement(s)" in " ".join(by_title["What is a Mutual Fund"].reasons)


def test_hybrid_funds_narrated_under_three_other_headings_is_not_reported_omitted():
    """Instance 3. One statement, narrated under Types, Equity funds and Debt funds."""
    guide = _topic("A Beginner's Guide to Mutual Funds")
    types = _topic("Types of mutual funds", parent=guide.id)
    equity = _topic("Equity funds", parent=types.id)
    debt = _topic("Debt funds", parent=types.id)
    hybrid = _topic("Hybrid funds", parent=types.id)
    hybrid_claim, equity_claim, debt_claim = uuid4(), uuid4(), uuid4()
    texts = {
        hybrid_claim: "Hybrid funds invest in a mix of shares and bonds.",
        equity_claim: "Equity funds invest mainly in company shares and aim for long-term growth.",
        debt_claim: "Debt funds invest mainly in bonds and other fixed-income securities.",
    }
    report = assess_coverage(
        inventory=[guide, types, equity, debt, hybrid],
        lesson_topic_ids=[guide.id, types.id, equity.id, debt.id, hybrid.id],
        topic_claims={
            types.id: [hybrid_claim],
            equity.id: [equity_claim, hybrid_claim],
            debt.id: [debt_claim, hybrid_claim],
        },
        claim_texts=texts,
        claim_extracted_for={
            hybrid_claim: types.id,
            equity_claim: equity.id,
            debt_claim: debt.id,
        },
        segments=[
            _segment(0, types, (hybrid_claim,), 5_000),
            _segment(1, equity, (equity_claim,), 8_000),
            _segment(2, equity, (hybrid_claim,), 5_000),
            _segment(3, debt, (debt_claim,), 8_000),
            _segment(4, debt, (hybrid_claim,), 5_000),
        ],
        rendered_output=False,
        omitted_topic_ids=[hybrid.id],
        lesson_title="A Beginner's Guide to Mutual Funds",
    )

    by_title = {t.title: t for t in report.topics}
    found = by_title["Hybrid funds"]
    assert found.coverage == "concise"
    assert found.claims_narrated == 1
    assert found.segment_indexes == (0, 2, 4)
    assert found.narration_ms == 15_000
    joined = " ".join(found.reasons)
    assert "passage 1 (under 'Types of mutual funds')" in joined
    assert "passage 3 (under 'Equity funds')" in joined
    assert "passage 5 (under 'Debt funds')" in joined
    # The repeats under Equity and Debt are about hybrid funds, not their own topics: reported, so
    # the report cannot call the lesson complete.
    assert {o.segment_index for o in report.off_topic} == {2, 4}
    assert not report.complete
    assert by_title["Equity funds"].claims_narrated == 1


def test_a_statement_about_a_sub_topic_under_its_parents_heading_is_not_off_topic():
    """A section on "Types of mutual funds" explains its topic by narrating what is true of each
    type; that is on-topic for the parent and is how the parent is explained."""
    guide = _topic("A Beginner's Guide to Mutual Funds")
    types = _topic("Types of mutual funds", parent=guide.id)
    equity = _topic("Equity funds", parent=types.id)
    equity_claim = uuid4()
    report = assess_coverage(
        inventory=[guide, types, equity],
        lesson_topic_ids=[guide.id, types.id, equity.id],
        topic_claims={equity.id: [equity_claim]},
        claim_texts={equity_claim: "Equity funds invest mainly in company shares."},
        claim_extracted_for={equity_claim: equity.id},
        segments=[_segment(0, types, (equity_claim,), 9_000)],
        rendered_output=False,
        lesson_title="A Beginner's Guide to Mutual Funds",
    )

    by_title = {t.title: t for t in report.topics}
    assert report.off_topic == ()
    assert by_title["Types of mutual funds"].coverage == "concise"
    assert by_title["Types of mutual funds"].claims_narrated == 1


def test_a_topic_whose_title_is_only_the_lessons_subject_does_not_absorb_other_topics_claims():
    guide = _topic("Mutual funds")
    expense = _topic("Expense ratio")
    claim = uuid4()
    report = assess_coverage(
        inventory=[guide, expense],
        lesson_topic_ids=[guide.id, expense.id],
        topic_claims={expense.id: [claim]},
        claim_texts={claim: "The expense ratio is the annual fee a mutual fund charges."},
        claim_extracted_for={claim: expense.id},
        segments=[_segment(0, expense, (claim,), 9_000)],
        rendered_output=False,
        lesson_title="Mutual funds",
    )

    by_title = {t.title: t for t in report.topics}
    assert by_title["Expense ratio"].claims_narrated == 1
    assert by_title["Mutual funds"].claims_narrated == 0


def test_a_claim_about_no_topic_still_counts_for_the_topic_it_was_extracted_for():
    """Nothing contradicts the extraction, so it is trusted (the old behaviour is the fallback)."""
    topic = _topic("Risk and return")
    claim = uuid4()
    report = assess_coverage(
        inventory=[topic],
        lesson_topic_ids=[topic.id],
        topic_claims={topic.id: [claim]},
        claim_texts={claim: "A higher payout usually comes with a greater chance of loss."},
        claim_extracted_for={claim: topic.id},
        segments=[_segment(0, topic, (claim,), 25_000)],
        rendered_output=False,
    )

    assert report.topics[0].claims_narrated == 1
    assert report.topics[0].coverage == "concise" or report.topics[0].coverage == "full"


def test_one_shared_word_does_not_move_a_statement_away_from_the_topic_it_was_extracted_for():
    """Found on the Mode C script page (2026-11-01). "A mutual fund holds many securities, allowing
    small investments to be spread across multiple companies or bonds" was extracted for
    "Diversification" and narrated under it, but the single stem "invest" it shares with "Costs of
    investing" and "Investment methods" made the report call it off-topic and advise a rewrite.
    One shared word is not evidence of another topic: that needs the topic's summary to describe
    the statement too."""
    from edutoon.domain.topic_alignment import topic_names, topics_a_claim_teaches

    titles = {
        "intro": "Introduction to mutual funds",
        "div": "Diversification",
        "costs": "Costs of investing",
        "methods": "Investment methods",
        "nav": "Net asset value (NAV)",
    }
    summaries = {
        "intro": "Explains what a mutual fund is.",
        "div": "Explains the concept of diversification and its importance in mutual fund "
        "investing.",
        "costs": "Outlines the different costs associated with investing in mutual funds, "
        "including expense ratios and exit load.",
        "methods": "Describes the two main methods of investing in mutual funds: lump sum "
        "investment and systematic investment plan.",
        "nav": "Describes the calculation and significance of the net asset value of a "
        "mutual fund.",
    }
    claim = (
        "A mutual fund holds many securities, allowing small investments to be spread across "
        "multiple companies or bonds."
    )
    names = topic_names(
        titles,
        [
            claim,
            "A mutual fund pools money from many investors.",
            "A mutual fund invests in bonds.",
        ],
        summaries=summaries,
        lesson_title="Mutual funds guide",
    )
    assert topics_a_claim_teaches(
        claim_text=claim,
        extracted_for="div",
        candidates=list(titles),
        names=names,
    ) == ("div",)
