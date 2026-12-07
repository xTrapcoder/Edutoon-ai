"""``domain.storyboard_provenance.without_empty_diagrams`` - pure.

Regression, from a real video: a diagram whose picture had been dropped was still drawn, as its
loose words in numbered boxes ("1 photovoltaic cells 2 convert 3 sunlight 4 electricity").
"""

from __future__ import annotations

from edutoon.domain.storyboard_provenance import without_empty_diagrams

NARRATION = "Photovoltaic cells convert sunlight into electricity."
LABELS = [{"text": "convert", "position": "left"}]
VISUAL = {"type": "process_flow", "nodes": [{"label": "sunlight"}, {"label": "electricity"}]}
TITLE = ("title_card", {"title": "Photovoltaic cells"})


def _diagram(**illustration):
    return (
        "labelled_diagram",
        {"illustration": {"description": "Cells", **illustration}, "labels": LABELS},
    )


def test_a_diagram_with_nothing_to_show_is_left_out_when_the_segment_has_other_scenes():
    scenes, changed = without_empty_diagrams([TITLE, _diagram()], NARRATION)
    assert scenes == [TITLE]
    assert changed == 1


def test_a_segments_only_scene_becomes_the_narration_as_text_never_loose_labels():
    [(template, content)], changed = without_empty_diagrams([_diagram()], NARRATION)
    assert template == "split_text_illustration"
    assert content["text"] == NARRATION
    assert "labels" not in content
    assert changed == 1


def test_a_diagram_with_a_real_picture_is_kept():
    scene = _diagram(visual=VISUAL)
    assert without_empty_diagrams([scene], NARRATION) == ([scene], 0)


def test_label_pills_under_a_text_scene_with_no_picture_are_removed():
    scene = (
        "split_text_illustration",
        {"text": NARRATION, "illustration": {"description": "d", "subject_labels": ["sunlight"]}},
    )
    [(_template, content)], changed = without_empty_diagrams([scene], NARRATION)
    assert content["illustration"] == {"description": "d"}
    assert changed == 1
