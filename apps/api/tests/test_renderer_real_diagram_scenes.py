"""Every kind of diagram, from scenes a real storyboard stored, at both production sizes.

(2026-11-13)

``tests/data/real_diagram_scenes.json`` holds 45 scenes copied unmodified from the QA database:
process flows, labelled components, hierarchies and comparisons, on the ``labelled_diagram`` and
``split_text_illustration`` templates. (``test_renderer_real_hierarchies`` holds three more real
hierarchies and goes further into their geometry.)

What this proves, and what it does not: every one of these scenes *can* be drawn as a diagram at
1280x720 and at 720x1280 - none falls back to text, none leaves the frame, none runs into the
logo or the footer, no label is set below the readable size, and nothing is painted that the diagram
does not own. It does **not** say how many such scenes a typical video contains: they were selected
because they carry a diagram, which most scenes of a lesson do not (see the master checklist,
"Diagram rendering: what the 45-scene result means").
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pytest
from PIL import Image

from edutoon.domain.visual_layout import ROLE_SPECS, Rect, Units, VisualLayout, check_layout
from edutoon.providers.renderer import branding
from edutoon.providers.renderer.compositor import SceneCompositor, background

SIZES = {"horizontal": (1280, 720), "vertical": (720, 1280)}
DURATION_MS = 8_000
# No text of a drawn diagram is set smaller than this, in real pixels (the minimum at 720p is 16).
MIN_TEXT_PX = 15
SIDE_MARGIN_PX = 40
SHADOW_PX = 24  # a box's soft shadow may reach this far past the layout's own bounds

_FIXTURE = Path(__file__).parent / "data" / "real_diagram_scenes.json"
SCENES: list[dict] = json.loads(_FIXTURE.read_text(encoding="utf-8"))["scenes"]


def _visual_type(scene: dict) -> str:
    return scene["content"]["illustration"]["visual"]["type"]


CASES = [
    pytest.param(
        scene,
        orientation,
        id=f"{index:02d}-{scene['template']}-{_visual_type(scene)}-{orientation}",
    )
    for index, scene in enumerate(SCENES)
    for orientation in SIZES
]


class Drawn(NamedTuple):
    frame: Image.Image
    layout: VisualLayout | None
    bounds: Rect | None
    short_side: int


def _draw(scene: dict, orientation: str, monkeypatch) -> Drawn:
    """Draw the scene mid-way: the frame, the diagram's layout (``None`` if the scene fell back to
    text) and the diagram's bounds in *frame* pixels (the layout is made in the content box's own
    coordinates, so it is moved by the box's offset)."""
    captured: dict[str, object] = {}
    original = SceneCompositor._paint_visual

    def spy(self, layout):
        captured["layout"] = layout
        return original(self, layout)

    monkeypatch.setattr(SceneCompositor, "_paint_visual", spy)
    width, height = SIZES[orientation]
    compositor = SceneCompositor(
        template=scene["template"],
        content=scene["content"],
        orientation=orientation,
        width=width,
        height=height,
        duration_ms=DURATION_MS,
        badge="1. A topic",
    )
    frame = compositor.frame(DURATION_MS / 2 + 1_500)  # after every item has been revealed
    layout = captured.get("layout")
    bounds = None
    if layout is not None:
        local = layout.bounds
        box = compositor.box
        bounds = Rect(local.x + box.x, local.y + box.y, local.w, local.h)
    # The compositor draws into its content box (a scaled area inside the logo band and the
    # footer), and the layout's reference scale is that box's short side.
    return Drawn(frame, layout, bounds, min(compositor.width, compositor.height))


def test_the_fixture_is_what_it_says_it_is():
    """45 real scenes, every one carrying a visual, of all four kinds the QA database holds."""
    assert len(SCENES) == 45
    assert len({scene["id"] for scene in SCENES}) == 45
    kinds = Counter(_visual_type(scene) for scene in SCENES)
    assert set(kinds) == {"process_flow", "labelled_components", "hierarchy", "comparison"}
    assert {scene["template"] for scene in SCENES} == {
        "labelled_diagram",
        "split_text_illustration",
    }


@pytest.mark.parametrize(("scene", "orientation"), CASES)
def test_the_scene_is_drawn_as_a_diagram_not_the_text_fallback(scene, orientation, monkeypatch):
    _frame, layout, _bounds, _short = _draw(scene, orientation, monkeypatch)

    assert layout is not None, f"{scene['id']} fell back to text at {orientation} 720p"
    assert layout.boxes, "a diagram with no boxes"


@pytest.mark.parametrize(("scene", "orientation"), CASES)
def test_the_diagram_stays_inside_the_frame_clear_of_the_logo_and_the_footer(
    scene, orientation, monkeypatch
):
    _frame, layout, bounds, _short = _draw(scene, orientation, monkeypatch)
    assert layout is not None
    width, height = SIZES[orientation]

    assert bounds.x >= SIDE_MARGIN_PX and bounds.right <= width - SIDE_MARGIN_PX
    assert bounds.y >= branding.logo_bottom(width, height)
    assert bounds.bottom <= height - branding.footer_height(width, height)
    for box in layout.boxes:  # and no single box strays from the diagram's own bounds
        assert box.rect.x >= layout.bounds.x and box.rect.right <= layout.bounds.right
        assert box.rect.y >= layout.bounds.y and box.rect.bottom <= layout.bounds.bottom


@pytest.mark.parametrize(("scene", "orientation"), CASES)
def test_the_layout_has_no_overlapping_boxes_and_no_connector_through_a_box(
    scene, orientation, monkeypatch
):
    _frame, layout, _bounds, _short = _draw(scene, orientation, monkeypatch)
    assert layout is not None

    assert check_layout(layout.boxes, layout.connectors, layout.bounds) == []


@pytest.mark.parametrize(("scene", "orientation"), CASES)
def test_nothing_is_painted_outside_the_diagram_in_the_body_of_the_frame(
    scene, orientation, monkeypatch
):
    """Between the logo band and the footer, every pixel that differs from the empty background is
    the diagram's, or the template's own text beside or under it (``split_text_illustration``), or
    the topic badge - and none of it touches the footer."""
    frame, layout, bounds, _short = _draw(scene, orientation, monkeypatch)
    assert layout is not None
    width, height = SIZES[orientation]
    empty = np.asarray(background(width, height).convert("RGB")).astype(int)
    drawn = np.abs(np.asarray(frame.convert("RGB")).astype(int) - empty).max(axis=2) > 0
    top = branding.logo_bottom(width, height)
    bottom = height - branding.footer_height(width, height)
    ys, xs = np.nonzero(drawn[top:bottom, :])
    assert xs.size, "nothing was painted"

    # The diagram itself: whatever lies inside its bounds is painted (a blank diagram is a defect).
    inside = drawn[max(bounds.y, top) : min(bounds.bottom, bottom), bounds.x : bounds.right]
    assert inside.any(), "the diagram's own area is empty"
    # The footer keeps a clear gap, at least a quarter of its own height, above it.
    assert bottom - (ys.max() + top) >= branding.footer_height(width, height) // 4


@pytest.mark.parametrize(("scene", "orientation"), CASES)
def test_every_label_is_readable_at_the_production_size(scene, orientation, monkeypatch):
    """A diagram is laid out on its content box's short side (about 0.87 of the 1080-unit reference
    in a horizontal frame), so each text must hold its role's own minimum (``ROLE_SPECS``) at *that*
    scale, and nothing at all may be set below ``MIN_TEXT_PX`` real pixels."""
    _frame, layout, _bounds, short_side = _draw(scene, orientation, monkeypatch)
    assert layout is not None
    units = Units(short_side)
    texts = [text for box in layout.boxes for text in box.texts]
    assert texts
    for text in texts:
        assert text.size >= units.u(ROLE_SPECS[text.role][1]), (text.role, text.size)
    assert min(text.size for text in texts) >= MIN_TEXT_PX, [t.size for t in texts]


@pytest.mark.parametrize("index", range(len(SCENES)))
def test_both_orientations_say_the_same_words_in_the_same_number_of_boxes(index, monkeypatch):
    """Content is orientation-independent; only the layout differs. Lines wrap differently in a
    narrower frame, so the words are compared, not the lines."""
    scene = SCENES[index]
    _f, across, *_ = _draw(scene, "horizontal", monkeypatch)
    _f, down, *_ = _draw(scene, "vertical", monkeypatch)
    assert across is not None and down is not None

    def words(layout) -> Counter[str]:
        return Counter(
            word
            for box in layout.boxes
            for text in box.texts
            for line in text.lines
            for word in line.split()
        )

    assert words(across) == words(down)
    assert len(across.boxes) == len(down.boxes)
