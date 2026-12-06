"""Diagrams derived from a segment's own narration (``domain.visual_derivation``).

Measured 2026-10-31: 6 of 793 scenes of a real lesson carried a diagram. These tests pin what is
derived, that nothing is invented, that an unstructured narration is left alone, and that a
derived scene draws at 720p with the logo and footer untouched.
"""

from __future__ import annotations

import numpy as np
import pytest

from edutoon.domain import visual as vis
from edutoon.domain.storyboard_provenance import check_provenance
from edutoon.domain.storyboard_template import validate_scene_content
from edutoon.domain.visual_derivation import (
    _without_acronym_aliases,
    derive_visual,
    with_derived_visual,
)
from edutoon.providers.renderer import branding
from edutoon.providers.renderer.compositor import SceneCompositor

SEQUENCE = (
    "The user uploads a legal document. Then the system extracts the text. "
    "Next the model categorises the document. Finally the results are shown to the user."
)
CYCLE = (
    "Feedback is collected from users. Then the model is retrained. "
    "Next the improved model is deployed. Finally new feedback is collected in a loop."
)
PARTS = (
    "The platform includes modules for case law analysis, a legal dashboard and a "
    "recommendation engine."
)
TYPES = (
    "There are two types of neural networks: Recurrent Neural Networks and Long Short-Term "
    "Memory networks."
)
LAYERS = "The architecture has three layers: presentation, business logic and data."
PLAIN = (
    "Data privacy matters a great deal in legal assistance. Users trust the system with "
    "sensitive documents, so it must protect them."
)


def test_a_sequence_becomes_a_process_flow_in_the_narrations_order():
    derived = derive_visual(SEQUENCE)
    assert derived is not None
    assert derived.spec["type"] == "process_flow"
    labels = [n["label"] for n in derived.spec["nodes"]]
    assert len(labels) == 4
    assert labels[0].startswith("User uploads") and labels[-1].startswith("Results")


def test_a_looping_sequence_becomes_a_cycle():
    derived = derive_visual(CYCLE)
    assert derived is not None and derived.spec["type"] == "cycle"


def test_an_enumeration_becomes_labelled_components_with_the_subject_as_the_hub():
    derived = derive_visual(PARTS)
    assert derived is not None
    assert derived.spec["type"] == "labelled_components"
    assert derived.spec["form"] == "hub"
    assert [p["label"] for p in derived.spec["parts"]] == [
        "Case law analysis",
        "Legal dashboard",
        "Recommendation engine",
    ]


def test_types_become_a_hierarchy_and_layers_a_stack():
    tree = derive_visual(TYPES)
    assert tree is not None and tree.spec["type"] == "hierarchy"
    assert all(n.get("parent") == 0 for n in tree.spec["nodes"][1:])
    stack = derive_visual(LAYERS)
    assert stack is not None and stack.spec["form"] == "layers"
    assert len(stack.spec["parts"]) == 3


def test_a_narration_with_no_structure_gets_no_diagram():
    assert derive_visual(PLAIN) is None
    assert derive_visual("") is None
    assert derive_visual("Short.") is None


def test_two_steps_are_not_a_flow():
    assert derive_visual("First the user signs in. Then the user uploads a file.") is None


def test_every_derived_visual_is_valid_and_made_only_of_the_narrations_words():
    for narration in (SEQUENCE, CYCLE, PARTS, TYPES, LAYERS):
        derived = derive_visual(narration)
        assert derived is not None
        vis.parse_visual(derived.spec)
        content = {"illustration": {"description": derived.description, "visual": derived.spec}}
        validate_scene_content("labelled_diagram", content)
        assert check_provenance(content, narration) == []


def test_long_items_are_cut_to_a_label_at_a_word_boundary_with_the_full_text_as_detail():
    narration = (
        "The system includes an extremely detailed analysis module, a dashboard and an engine."
    )
    derived = derive_visual(narration)
    assert derived is not None
    first = derived.spec["parts"][0]
    assert len(first["label"]) <= vis.LABEL_MAX_CHARS
    assert not first["label"].lower().endswith((" a", " of", " for", " the"))


def test_a_list_of_clauses_is_not_mistaken_for_parts():
    narration = (
        "The service includes features that let the user upload a document, request a "
        "summary of every clause, and download the final report afterwards."
    )
    assert derive_visual(narration) is None


def test_the_same_narration_always_gives_the_same_visual():
    assert derive_visual(SEQUENCE) == derive_visual(SEQUENCE)


def test_the_first_bullet_scene_is_replaced_and_the_others_are_kept():
    scenes = [
        ("title_card", {"title": "Platform"}),
        ("bullet_points", {"bullets": ["Modules", "Dashboard"]}),
        ("bullet_points", {"bullets": ["Engine", "Reports"]}),
    ]
    out, kind = with_derived_visual(scenes, PARTS)
    assert kind == "labelled_components"
    assert [t for t, _ in out] == ["title_card", "labelled_diagram", "bullet_points"]
    assert out[2] == scenes[2]


def test_a_visual_the_model_already_wrote_is_never_replaced():
    own = {
        "illustration": {
            "description": "Steps",
            "visual": {"type": "process_flow", "nodes": [{"label": "A"}, {"label": "B"}]},
        }
    }
    scenes = [("labelled_diagram", own), ("bullet_points", {"bullets": ["x one", "y two"]})]
    out, kind = with_derived_visual(scenes, SEQUENCE)
    assert kind is None and out == scenes


def test_no_bullet_scene_or_no_structure_leaves_the_scenes_unchanged():
    only_title = [("title_card", {"title": "Platform"})]
    assert with_derived_visual(only_title, PARTS) == (only_title, None)
    bullets = [("bullet_points", {"bullets": ["a b", "c d"]})]
    assert with_derived_visual(bullets, PLAIN) == (bullets, None)


# --- drawing at 720p ---------------------------------------------------------------------------


def _frame(narration: str, orientation: str, size: tuple[int, int]):
    out, _ = with_derived_visual([("bullet_points", {"bullets": ["a b", "c d"]})], narration)
    template, content = out[0]
    assert template == "labelled_diagram"
    comp = SceneCompositor(
        template=template,
        content=content,
        orientation=orientation,
        width=size[0],
        height=size[1],
        duration_ms=12_000,
    )
    return comp.frame(11_000).convert("RGB")


@pytest.mark.parametrize(
    ("orientation", "size"), [("horizontal", (1280, 720)), ("vertical", (720, 1280))]
)
@pytest.mark.parametrize("narration", [SEQUENCE, CYCLE, PARTS, TYPES, LAYERS])
def test_a_derived_visual_draws_inside_the_content_box_and_keeps_logo_and_footer(
    narration, orientation, size
):
    frame = np.asarray(_frame(narration, orientation, size))
    width, height = size
    # Compared with a text-only scene of the same size: the logo plate and footer are identical.
    plain = SceneCompositor(
        template="bullet_points",
        content={"bullets": ["a b", "c d"]},
        orientation=orientation,
        width=width,
        height=height,
        duration_ms=12_000,
    )
    reference = np.asarray(plain.frame(11_000).convert("RGB"))
    logo_x, logo_y = branding.logo_position(width, height)
    plate = branding.logo_plate(width, height)
    region = (slice(logo_y, logo_y + plate.height), slice(logo_x, logo_x + plate.width))
    assert np.array_equal(frame[region], reference[region])
    footer_top = height - branding.footer_height(width, height)
    assert np.array_equal(frame[footer_top:], reference[footer_top:])
    # Something other than the background was drawn in the middle.
    middle = frame[height // 4 : height * 3 // 4]
    assert (middle != reference[height // 4 : height * 3 // 4]).any()


# --- regressions from the 2026-10-31 PDF run ----------------------------------------------------


def test_a_contrast_sentence_is_not_turned_into_parts():
    """The first real run drew "Unlike home loans" as a hub of "Personal loans are more" and
    "Improving a property" from this sentence."""
    narration = (
        "Unlike home loans, which are specifically for buying or improving a property, personal "
        "loans are more flexible."
    )
    assert derive_visual(narration) is None


def test_a_summary_with_involves_becomes_parts():
    narration = (
        "This process involves filling in a form, checking documents, reviewing a credit report, "
        "and deciding on approval."
    )
    derived = derive_visual(narration)
    assert derived is not None and derived.spec["type"] == "labelled_components"
    assert len(derived.spec["parts"]) == 4


def test_items_that_are_clauses_are_not_parts():
    narration = (
        "The report includes what the lender thinks, how the score is built and who is liable."
    )
    assert derive_visual(narration) is None


# --- a diagram may only use words the narration says --------------------------------------------


def test_a_model_written_diagram_with_words_the_narration_never_says_is_reported():
    from edutoon.domain.storyboard_provenance import ungrounded_visual_words

    narration = "Home loans buy a house. Personal loans can be used for any personal need."
    comparison = {
        "type": "comparison",
        "relation": "versus",
        "columns": [
            {"heading": "Home loans", "points": ["buy a house", "fixed interest rates"]},
            {"heading": "Personal loans", "points": ["any personal need", "short-term financing"]},
        ],
    }
    assert ungrounded_visual_words(comparison, narration) == [
        "fixed",
        "interest",
        "rate",
        "financing",
        "short-term",
    ]


def test_a_diagram_made_only_of_narrated_words_is_grounded():
    from edutoon.domain.storyboard_provenance import ungrounded_visual_words

    narration = "Home loans buy a house. Personal loans can be used for any personal need."
    comparison = {
        "type": "comparison",
        "relation": "versus",
        "columns": [
            {"heading": "Home loans", "points": ["buy a house", "any personal need"]},
            {"heading": "Personal loans", "points": ["any personal need", "buy a house"]},
        ],
    }
    assert ungrounded_visual_words(comparison, narration) == []


def test_the_same_diagram_is_never_added_twice_in_one_lesson():
    used: set[str] = set()
    scenes = [("bullet_points", {"bullets": ["Modules", "Dashboard"]})]
    first, kind = with_derived_visual(scenes, PARTS, already_used=used)
    again, second = with_derived_visual(scenes, PARTS, already_used=used)
    assert kind == "labelled_components" and second is None
    assert again == scenes and len(used) == 1


def test_a_recap_sentence_titles_the_diagram_with_what_was_covered():
    narration = "We covered Credit and Loans: Loan Application, Types of Loans and Credit Score."
    derived = derive_visual(narration)
    assert derived is not None
    assert derived.spec["subject"] == "Credit and Loans"


def test_a_clause_is_not_used_as_the_subject_of_a_diagram():
    """The keywords run drew "Interest is compounded" as a hub of "Monthly" and "Annually"."""
    assert derive_visual("Interest is compounded monthly or annually.") is None


# --- found in a rendered lesson (2026-10-31): a restated acronym, a cut-off subject ------------


def test_an_acronym_that_restates_the_item_before_it_is_not_a_third_part() -> None:
    narration = (
        "There are two main ways to invest in mutual funds: lump sum and systematic investment "
        "plans, or SIPs."
    )

    derived = derive_visual(narration)

    assert derived is not None
    assert [part["label"] for part in derived.spec["parts"]] == [  # type: ignore[index]
        "Lump sum",
        "Systematic investment plans",
    ]
    assert derived.spec["subject"] == "Main ways to invest"


def test_only_an_acronym_that_is_the_initials_of_the_item_before_it_is_dropped() -> None:
    assert _without_acronym_aliases(["Lump sum", "Systematic investment plans", "SIPs"]) == [
        "Lump sum",
        "Systematic investment plans",
    ]
    assert _without_acronym_aliases(["Systematic investment plan", "SIP"]) == [
        "Systematic investment plan"
    ]
    assert _without_acronym_aliases(["Gateway", "API"]) == ["Gateway", "API"]  # not its initials
    assert _without_acronym_aliases(["SIP", "Lump sum"]) == ["SIP", "Lump sum"]  # nothing before


def test_a_subject_is_a_name_never_a_lead_cut_off_mid_phrase() -> None:
    narration = (
        "Diversification involves spreading money across various investments. This means "
        "investing in different types of securities, such as stocks and bonds."
    )

    derived = derive_visual(narration)

    assert derived is not None
    assert [node["label"] for node in derived.spec["nodes"]] == [  # type: ignore[index]
        "Securities",
        "Stocks",
        "Bonds",
    ]


def test_no_diagram_is_better_than_a_subject_that_does_not_fit_cleanly() -> None:
    narration = (
        "The extraordinarily comprehensive regulatory compliance framework includes audits, "
        "reviews and reports."
    )

    derived = derive_visual(narration)

    assert derived is None or len(str(derived.spec.get("subject", "x"))) <= 28


# --- the division form (measured 2026-11-16: 49 of 1,655 stored segments derived a diagram; real
# narrations such as these were left as bullets) --------------------------------------------------

DIVIDES_INCOME = "This guideline divides your income into three parts: needs, wants, and savings."
GROUPED_ROLES = (
    "These roles are grouped into three categories: interpersonal, informational, and decisional."
)
CLASSIFIED = (
    "Investments can be broadly classified into two types: financial and non-financial assets."
)
ACTORS = "In the Use Case Diagram, two main actors are identified: the User and the System."


def test_a_narration_that_divides_a_thing_into_parts_is_a_hub_named_for_that_thing():
    derived = derive_visual(DIVIDES_INCOME)
    assert derived is not None and derived.spec["type"] == "labelled_components"
    assert derived.spec["subject"] == "Your income"
    assert [p["label"] for p in derived.spec["parts"]] == ["Needs", "Wants", "Savings"]


def test_things_grouped_or_classified_into_types_become_a_hierarchy():
    roles = derive_visual(GROUPED_ROLES)
    assert roles is not None and roles.spec["type"] == "hierarchy"
    assert [n["label"] for n in roles.spec["nodes"]] == [
        "Roles",
        "Interpersonal",
        "Informational",
        "Decisional",
    ]
    investments = derive_visual(CLASSIFIED)
    assert investments is not None and investments.spec["type"] == "hierarchy"
    assert investments.spec["nodes"][0] == {"label": "Investments"}


def test_a_counted_list_the_narration_names_is_a_hub_named_for_the_counted_noun():
    derived = derive_visual(ACTORS)
    assert derived is not None and derived.spec["subject"] == "Main actors"
    assert [p["label"] for p in derived.spec["parts"]] == ["User", "System"]


def test_division_diagrams_are_valid_and_made_only_of_the_narrations_words():
    for narration in (DIVIDES_INCOME, GROUPED_ROLES, CLASSIFIED, ACTORS):
        derived = derive_visual(narration)
        assert derived is not None
        content = {"illustration": {"description": derived.description, "visual": derived.spec}}
        validate_scene_content("labelled_diagram", content)
        assert check_provenance(content, narration) == []


@pytest.mark.parametrize(
    "narration",
    [
        # no list follows the colon-less division: nothing to draw
        "This guideline divides your income into three parts.",
        # the items are clauses, not names
        "Work is divided into three stages: gather what the customer needs, build it and ship it.",
        # a division with no items is not a list
        "The market was split into several groups: it shrank.",
        "Two main actors are identified in the study and they were tired.",
    ],
)
def test_a_division_that_lists_nothing_nameable_is_left_as_it_was(narration):
    assert derive_visual(narration) is None
