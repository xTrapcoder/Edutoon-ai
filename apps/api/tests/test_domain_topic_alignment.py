"""A heading is not proof of content - claim placement, off-topic passages and named concepts.

Regressions from real runs (2026-10-28 audit, ``scripts/audit_coverage.py``):

- the NISM-Series-XXI-A workbook: "Taxation in PMS" was given investor-goal and KYC facts through
  its generic keywords, so its only passage taught "Different investors have varying goals" under
  the Taxation heading, and its own dividend-tax fact went to "Performance Measurement". The claims
  below are that project's real supported claims for six of its topics;
- "Software Verification, Validation and Testing": "Next, we have integration testing" cited
  "System testing is a level of testing where the integrated system is tested as a whole", and a
  later draft "First, let's talk about module testing" cited system and validation claims.
"""

from __future__ import annotations

from collections.abc import Hashable

from edutoon.domain.claim_dedupe import (
    ClaimRef,
    TopicClaims,
    dedupe_claims_across_topics,
    fit_stem,
)
from edutoon.domain.topic_alignment import (
    AlignmentSegment,
    claim_belongs_to,
    off_topic_segments,
    topic_names,
    unnamed_concepts,
)

NISM_TITLE = "Series XXI A PMS Distributors Certifications June 2025.docx"

NISM_TOPICS = [
    (
        "Certification Examination for Portfolio Management Service Distributors",
        "certification, examination, Portfolio, Management, Service, Distributors, knowledge, "
        "benchmark",
        "Examination aims to create a common minimum knowledge benchmark for PMS distributors.",
    ),
    (
        "Investments and Securities Markets",
        "investments, securities, markets, financial, capital, flow, institutions",
        "Introduction to investments, securities markets, and their importance in financial "
        "markets.",
    ),
    (
        "Operational Aspects of Portfolio Managers",
        "operational, aspects, Portfolio, Managers, investing, disclosures, onboarding, liability",
        "Operational aspects including entities eligible to invest, disclosures, onboarding, and "
        "liability in case of default.",
    ),
    (
        "Performance Measurement and Evaluation",
        "performance, measurement, evaluation, rate, return, risk, benchmarks, attributions",
        "Performance measurement and evaluation methods, including rate of return, risk measures, "
        "and benchmarking.",
    ),
    (
        "Taxation in PMS",
        "taxation, PMS, investors, asset, classes, reporting, capital, gains",
        "Taxation rules for PMS, including categories of investors, taxation of different asset "
        "classes, and reporting.",
    ),
    (
        "Regulatory, Governance, and Ethical Aspects",
        "regulatory, governance, ethical, aspects, money, laundering, insider, trading",
        "Regulatory, governance, and ethical aspects of portfolio managers, including prevention "
        "of money laundering and insider trading.",
    ),
]

NISM_CLAIMS = {
    "Certification Examination for Portfolio Management Service Distributors": [
        "The certification examination aims to establish a common minimum knowledge benchmark for "
        "PMS distributors.",
        "Portfolio management services include various types such as mutual funds, real estate "
        "investment trusts, infrastructure investment trusts and alternative investment funds.",
        "Portfolio managers have general responsibilities including administration of investors' "
        "portfolios.",
        "The examination covers operational aspects like on-boarding of clients and disclosures to "
        "prospective clients.",
        "Performance reporting to investors is an important aspect of portfolio management "
        "services.",
        "Asset allocation is a crucial decision in the portfolio management process.",
    ],
    "Investments and Securities Markets": [
        "Investors pursue capital preservation to minimize the risk of losing their initial "
        "investment.",
        "Capital appreciation is a goal for investors who are willing to take risks for potential "
        "long-term gains.",
        "Current income is sought by investors who need regular payments from their investments.",
        "The required rate of return includes compensation for time value, inflation, and risk.",
        "Higher risk investments typically offer higher potential returns, but also come with "
        "greater uncertainty.",
        "Political risk can affect investments due to government actions, policy changes, or "
        "instability.",
        "Regulatory risk involves the impact of changes in laws or policies on investments.",
    ],
    "Operational Aspects of Portfolio Managers": [
        "Portfolio managers must disclose penalties, findings of inspection or investigation, and "
        "any pending litigation or proceedings by SEBI or other regulatory authorities.",
        "The disclosure document must be provided to prospective clients before signing the "
        "agreement in Portfolio Management Services (PMS).",
        "KYC requirements include verification of proof of identity, proof of residence, and PAN "
        "card for investors in PMS.",
        "Portfolio managers must maintain an audit trail of all activities related to the "
        "management of funds and securities, including order placement, trade execution, and "
        "trade allocation.",
        "The agreement between the portfolio manager and the client defines investment "
        "objectives, services, and mutual rights, liabilities, and obligations.",
        "Portfolio managers are required to report suspicious transactions to the Financial "
        "Intelligence Unit - India within 7 working days.",
        "High Water Mark is a performance-based fee structure that ensures fund managers are "
        "compensated only for net positive returns above the investor’s previous highest "
        "portfolio value.",
        "Hurdle Rate is the minimum return a fund must generate before the fund manager can charge "
        "a performance fee.",
    ],
    "Performance Measurement and Evaluation": [
        "Performance measurement involves calculating the rate of return for each year, such as "
        "-5.00% in 2015 and 30.75% in 2018.",
        "The total risk in a portfolio can be measured using the standard deviation of returns, "
        "which quantifies the degree of fluctuation around the average return.",
        "Benchmarking involves comparing a portfolio's performance against a suitable index, such "
        "as NIFTY 50 or NIFTY Mid Cap Index.",
        "The security selection effect measures how well a portfolio's chosen stocks performed "
        "relative to the benchmark within the same sector.",
        "The interaction effect captures the combined influence of both allocation and selection "
        "decisions in a portfolio.",
        "The total attribution effect combines the asset allocation effect, security selection "
        "effect, and interaction effect to explain the outperformance of a portfolio.",
        "Resident Individuals in India are taxed on their global income if they stay in India for "
        "182 days or more in a financial year.",
    ],
    "Taxation in PMS": [
        "Long-term capital gains (LTCG) on equity investments in PMS are taxed at 12.5% if held "
        "for more than 12 months, with a Rs.1.25 lakh annual exemption.",
        "Losses from derivatives in PMS can be set off against other income, with a carry-forward "
        "period of 8 years.",
        "NRIs investing in PMS through NRE accounts can repatriate funds back to their foreign "
        "country, while NRO accounts are non-repatriable and subject to Indian taxation.",
        "Short-term capital gains (STCG) on equity holdings by NRIs in PMS are taxed at 15% if "
        "sold within 12 months.",
        "Dividend income for NRIs in PMS is taxable at applicable slab rates, with 20% TDS.",
    ],
    "Regulatory, Governance, and Ethical Aspects": [
        "Portfolio managers must register with SEBI under the SEBI (Portfolio Managers) "
        "Regulations, 2020.",
        "Portfolio managers are required to inform SEBI if any information previously submitted is "
        "found to be false or misleading.",
        "Portfolio managers must segregate clients' funds and securities from their own.",
        "Portfolio managers must furnish periodic reports to clients containing details of "
        "portfolio composition, transactions, and expenses.",
        "Portfolio managers must ensure compliance with prudential limits on investments as "
        "specified by SEBI.",
        "PMS distributors must adhere to SEBI (Portfolio Managers) Regulations, 2020 and maintain "
        "high standards of integrity.",
        "PMS distributors must disclose all material information to clients, including "
        "distribution commissions.",
        "PMS distributors must maintain confidentiality of clients' details and transactions.",
    ],
}

TAXATION = "Taxation in PMS"


def _nism_lesson() -> list[TopicClaims]:
    return [
        TopicClaims(
            title,
            title,
            [ClaimRef(text, text) for text in NISM_CLAIMS[title]],
            keywords=tuple(keywords.split(", ")),
            summary=summary,
        )
        for title, keywords, summary in NISM_TOPICS
    ]


def _placed() -> dict[Hashable, list[ClaimRef]]:
    return dedupe_claims_across_topics(_nism_lesson(), lesson_title=NISM_TITLE)


def _texts(result: dict[Hashable, list[ClaimRef]], title: str) -> str:
    return " | ".join(claim.text for claim in result[title])


# --- the stem that matches a title to a claim ----------------------------------------------------


def test_a_title_matches_the_derived_forms_of_its_subject() -> None:
    assert {fit_stem(word) for word in ("taxation", "taxed", "taxe", "taxable")} == {"tax"}
    assert fit_stem("testing") == fit_stem("tester") == "test"
    assert fit_stem("investment") == fit_stem("investor") == "invest"
    assert fit_stem("regulatory") == fit_stem("regulation")


def test_short_words_are_not_cut_down_to_something_else() -> None:
    assert fit_stem("water") == "water"
    assert fit_stem("order") == "order"
    assert fit_stem("error") == "error"


# --- placement: Taxation in PMS keeps its tax facts, and only tax facts --------------------------


def test_taxation_in_pms_keeps_every_one_of_its_own_tax_facts() -> None:
    result = _placed()

    taxation = [claim.text for claim in result[TAXATION]]
    for own in NISM_CLAIMS[TAXATION]:
        assert own in taxation
    # Its dividend-tax fact used to go to "Performance Measurement" (through the keyword "rate").
    assert "Dividend income" not in _texts(result, "Performance Measurement and Evaluation")


def test_taxation_in_pms_is_given_nothing_but_tax_facts() -> None:
    result = _placed()

    taxation = _texts(result, TAXATION)
    assert "capital preservation" not in taxation
    assert "Capital appreciation" not in taxation
    assert "Current income is sought" not in taxation
    assert "KYC" not in taxation
    # Exactly its own five, and the one tax fact extracted under "Performance Measurement".
    resident = NISM_CLAIMS["Performance Measurement and Evaluation"][-1]
    assert {claim.text for claim in result[TAXATION]} == {*NISM_CLAIMS[TAXATION], resident}


def test_investor_goals_stay_with_investments_and_securities_markets() -> None:
    investments = _texts(_placed(), "Investments and Securities Markets")

    assert "capital preservation" in investments
    assert "Current income is sought" in investments


def test_regulatory_obligations_stay_with_the_regulatory_topic() -> None:
    regulatory = _texts(_placed(), "Regulatory, Governance, and Ethical Aspects")

    assert "must register with SEBI" in regulatory
    assert "maintain confidentiality" in regulatory


def test_kyc_stays_with_operational_aspects() -> None:
    assert "KYC" in _texts(_placed(), "Operational Aspects of Portfolio Managers")


def test_a_fact_does_not_move_on_a_meta_word_and_a_generic_keyword() -> None:
    # "including" and "investors" are all the KYC fact shares with Taxation's summary and keywords.
    lesson = [
        TopicClaims(
            "ops",
            "Operational Aspects of Portfolio Managers",
            [ClaimRef("kyc", "KYC requirements include proof of identity for investors.")],
            summary="Onboarding of clients, disclosures and liability.",
        ),
        TopicClaims(
            "tax",
            "Taxation",
            [
                ClaimRef("t1", "Long-term gains are taxed at 12.5%."),
                ClaimRef("t2", "Tax losses can be set off."),
            ],
            keywords=("investors", "capital"),
            summary="Taxation rules, including categories of investors.",
        ),
    ]

    result = dedupe_claims_across_topics(lesson)

    assert [claim.id for claim in result["ops"]] == ["kyc"]
    assert [claim.id for claim in result["tax"]] == ["t1", "t2"]


# --- off-topic passages ---------------------------------------------------------------------------


def test_the_taxation_passage_that_teaches_investor_goals_is_off_topic() -> None:
    claims = {
        "goal1": NISM_CLAIMS["Investments and Securities Markets"][0],
        "goal2": NISM_CLAIMS["Investments and Securities Markets"][2],
        "tax1": NISM_CLAIMS[TAXATION][0],
    }
    extracted = {"goal1": "inv", "goal2": "inv", "tax1": "tax"}
    titles = {"inv": "Investments and Securities Markets", "tax": TAXATION}
    names = topic_names(titles, list(claims.values()), lesson_title=NISM_TITLE)

    flagged = off_topic_segments(
        [
            AlignmentSegment(index=0, topic_id="inv", claim_ids=("goal1",)),
            # "Different investors have varying goals, such as capital preservation or seeking
            # current income." - the real passage, under the Taxation heading.
            AlignmentSegment(index=1, topic_id="tax", claim_ids=("goal1", "goal2")),
            AlignmentSegment(index=2, topic_id="tax", claim_ids=("tax1",)),
            AlignmentSegment(index=3, topic_id="tax", claim_ids=()),  # a hand-off is not judged
        ],
        claim_texts=claims,
        extracted_for=extracted,
        names=names,
        lesson_topic_ids=["inv", "tax"],
    )

    assert [(f.index, f.topic_id, f.cited_topic_ids) for f in flagged] == [(1, "tax", ("inv",))]


def test_a_claim_the_heading_names_belongs_to_it_wherever_it_was_extracted() -> None:
    claim = NISM_CLAIMS["Performance Measurement and Evaluation"][-1]  # resident individuals taxed
    names = topic_names(
        {"perf": "Performance Measurement and Evaluation", "tax": TAXATION},
        [claim],
        lesson_title=NISM_TITLE,
    )

    assert claim_belongs_to("tax", claim_text=claim, extracted_for="perf", names=names)


def test_a_passage_of_a_shared_section_may_cite_any_of_its_topics() -> None:
    claims = {"b1": "Brewing methods include pour-over and espresso."}
    names = topic_names({"a": "Coffee origins", "b": "Brewing methods"}, list(claims.values()))

    flagged = off_topic_segments(
        [AlignmentSegment(index=0, topic_id="a", claim_ids=("b1",), section_topic_ids=("a", "b"))],
        claim_texts=claims,
        extracted_for={"b1": "b"},
        names=names,
        lesson_topic_ids=["a", "b"],
    )

    assert flagged == ()


def test_a_summary_that_describes_a_claim_makes_it_belong() -> None:
    # "Some animals eat plants. We call these herbivores." under "Consumers in Ecosystems": the
    # claim was extracted for another topic, but the heading's summary describes it.
    claim = "Herbivores are animals that eat plants, like cows eating grass."
    names = topic_names(
        {"what": "What is an ecosystem?", "cons": "Consumers in Ecosystems"},
        [claim],
        summaries={"cons": "Herbivores eat plants, carnivores eat animals, omnivores eat both."},
    )

    assert claim_belongs_to("cons", claim_text=claim, extracted_for="what", names=names)


# --- named concepts -------------------------------------------------------------------------------

SYSTEM_TESTING = (
    "System testing is a level of testing where the integrated system is tested as a whole."
)
VALIDATION = "Validation typically includes functional, system, and acceptance testing."
VV_TITLES = (
    "Software Verification, Validation and Testing. Software Testing Levels. Dynamic Testing"
)


def test_integration_testing_cited_with_a_system_testing_claim_is_a_mismatch() -> None:
    passage = "Next, we have integration testing. This checks how different modules work together."

    assert unnamed_concepts(passage, [SYSTEM_TESTING]) == ("integration testing",)
    assert unnamed_concepts(passage, [SYSTEM_TESTING], title_text=VV_TITLES) == (
        "integration testing",
    )


def test_module_testing_cited_with_validation_claims_is_a_mismatch() -> None:
    assert unnamed_concepts(
        "First, let's talk about module testing.",
        [VALIDATION, SYSTEM_TESTING],
        title_text=VV_TITLES,
    ) == ("module testing",)


def test_another_kind_of_risk_is_a_mismatch() -> None:
    assert unnamed_concepts(
        "Credit risk is the chance a borrower does not repay.",
        ["Default risk is the risk that a borrower fails to repay."],
    ) == ("credit risk",)


def test_fair_paraphrases_are_not_concept_mismatches() -> None:
    cases = [
        ("System testing checks the whole integrated system.", [SYSTEM_TESTING]),
        ("Unit testing checks small parts.", ["Testing at the unit level checks the small parts."]),
        (
            "Black box testing looks only at inputs and outputs.",
            ["Black-box testing examines inputs and outputs."],
        ),
        (
            "Regression testing re-runs old tests after a change.",
            ["Regression tests are re-run after every change."],
        ),
        (
            "Validation includes functional testing, system testing and acceptance testing.",
            [VALIDATION],
        ),
        (
            "Market risk affects all investments.",
            ["Systematic risk, also called market risk, affects the whole market."],
        ),
        (
            "Long-term capital gains on equity are taxed at 12.5%.",
            [NISM_CLAIMS[TAXATION][0]],
        ),
        ("The first step is planning.", ["The planning step comes before the design step."]),
    ]
    for passage, claims in cases:
        assert unnamed_concepts(passage, claims) == (), passage


def test_a_verb_and_its_object_are_not_a_concept() -> None:
    # Real false positives before the naming-context rule: "Plants convert light" made "absorbs
    # light" look like a rival concept, and "it provides energy" a kind of energy.
    assert (
        unnamed_concepts(
            "Chlorophyll absorbs light to power the reaction.", ["Plants convert light to energy."]
        )
        == ()
    )
    assert (
        unnamed_concepts(
            "This process is crucial because it provides energy.",
            ["Photosynthesis turns light energy into chemical energy."],
            title_text="Photosynthesis: how plants turn light into energy",
        )
        == ()
    )


def test_with_titles_a_subject_word_is_not_a_rival_concept() -> None:
    # "heart valves" in a lesson about the heart is the general term, not another kind of valve.
    assert (
        unnamed_concepts(
            "Now, let's talk about the heart valves.",
            ["The tricuspid valve separates the right atrium from the right ventricle."],
            title_text="Human heart. Heart Valves",
        )
        == ()
    )


def test_describing_words_are_not_concept_modifiers() -> None:
    assert (
        unnamed_concepts(
            "Let's talk about the simplest bridge design: the beam bridge.",
            ["A beam bridge is supported at each end; a truss bridge uses triangles."],
            title_text="Bridges. Beam Bridge. Truss Bridge",
        )
        == ()
    )


def test_comparatives_are_not_concept_modifiers() -> None:
    # Real false positive (QA scanned tides): "these smaller tides" against "spring tides".
    assert (
        unnamed_concepts(
            "During the first and last quarter of the Moon, we observe these smaller tides.",
            [
                "Neap tides happen when the Sun and Moon pull at right angles; spring tides are "
                "larger."
            ],
            title_text="Moon and tides. Neap Tides. Spring Tides",
        )
        == ()
    )
