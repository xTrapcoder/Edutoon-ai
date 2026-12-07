"""Hierarchy diagrams taken from real storyboards, drawn at the production sizes (2026-11-12).

The earlier visual tests draw synthetic visuals at half size. These use the scenes a real lesson
stored (a three-way split, a nested tree with detail lines, a two-level tree with details) and the
real compositor at 1280x720 and 720x1280, because a vertical video is where a tree has the least
room. What is held: the diagram is drawn (not the text fallback), it stays inside the frame and
clear of the logo and the footer, nothing else is painted in the body of the frame, its type is
readable, and each orientation is its own design (rows of siblings across; an indented outline
down).
"""

from __future__ import annotations

import numpy as np
import pytest

from edutoon.domain.visual_layout import Rect
from edutoon.providers.renderer import branding
from edutoon.providers.renderer.compositor import SceneCompositor, background

SIZES = {"horizontal": (1280, 720), "vertical": (720, 1280)}
DURATION_MS = 8_000
MIN_TEXT_PX = 15  # no label of a drawn diagram may be set smaller than this at a 720 short side
SIDE_MARGIN_PX = 40
SHADOW_PX = 24  # a box's soft shadow may reach this far past the layout's own bounds

# Copied from the QA database (script_segment_scenes.content): what a real storyboard stores.
REAL_SCENES = {
    "mutual_funds_three_ways": {
        "illustration": {
            "visual": {
                "type": "hierarchy",
                "nodes": [
                    {"label": "Mutual funds"},
                    {"label": "Equity", "parent": 0},
                    {"label": "Debt", "parent": 0},
                    {"label": "Hybrid funds", "parent": 0},
                ],
            },
            "description": "Mutual funds, by type",
        },
        "rules_version": 2,
    },
    "mauna_loa_nested_with_details": {
        "labels": [
            {"text": "Mauna Loa", "position": "centre"},
            {"text": "lava type", "position": "bottom"},
            {"text": "shape", "position": "top"},
        ],
        "illustration": {
            "visual": {
                "type": "hierarchy",
                "nodes": [
                    {"label": "Mauna Loa", "detail": "volcano"},
                    {"label": "lava type", "detail": "affects shape", "parent": 0},
                    {"label": "pahoehoe", "detail": "flows smoothly", "parent": 1},
                    {"label": "a'a", "detail": "flows in chunks", "parent": 1},
                ],
            },
            "description": "Mauna Loa volcano with different lava types affecting its shape",
        },
    },
    "seed_root_stem_with_details": {
        "illustration": {
            "visual": {
                "type": "hierarchy",
                "nodes": [
                    {"label": "seed", "detail": "embryo and nutrients"},
                    {"label": "root", "detail": "absorbs water and nutrients", "parent": 0},
                    {"label": "stem", "detail": "supports plant", "parent": 0},
                ],
            },
            "description": "A seed, by part",
        },
    },
}


def _draw(name: str, orientation: str, monkeypatch):
    """Draw the scene mid-way; return the frame, the diagram's layout (``None`` if the scene fell
    back to text) and the diagram's bounds in *frame* pixels. A layout is made in the content box's
    own coordinates and placed at the box's offset, which is the frame's origin in a vertical video
    but not in a horizontal one."""
    captured: dict[str, object] = {}
    original = SceneCompositor._paint_visual

    def spy(self, layout):
        captured["layout"] = layout
        return original(self, layout)

    monkeypatch.setattr(SceneCompositor, "_paint_visual", spy)
    width, height = SIZES[orientation]
    compositor = SceneCompositor(
        template="labelled_diagram",
        content=REAL_SCENES[name],
        orientation=orientation,
        width=width,
        height=height,
        duration_ms=DURATION_MS,
        badge="1. A topic",
    )
    frame = compositor.frame(DURATION_MS / 2)
    layout = captured.get("layout")
    bounds = None
    if layout is not None:
        local = layout.bounds
        box = compositor.box
        bounds = Rect(local.x + box.x, local.y + box.y, local.w, local.h)
    return frame, layout, bounds


CASES = [(name, orientation) for name in REAL_SCENES for orientation in SIZES]


@pytest.mark.parametrize(("name", "orientation"), CASES)
def test_a_real_hierarchy_is_drawn_as_a_diagram_not_the_text_fallback(
    name, orientation, monkeypatch
):
    _frame, layout, bounds = _draw(name, orientation, monkeypatch)

    assert layout is not None, f"{name} fell back to text at {orientation} 1080p"
    assert len(layout.boxes) == len(REAL_SCENES[name]["illustration"]["visual"]["nodes"])
    assert len(layout.connectors) == len(layout.boxes) - 1  # a tree: one line per child


@pytest.mark.parametrize(("name", "orientation"), CASES)
def test_the_diagram_stays_inside_the_frame_clear_of_the_logo_and_the_footer(
    name, orientation, monkeypatch
):
    _frame, layout, bounds = _draw(name, orientation, monkeypatch)
    assert layout is not None
    width, height = SIZES[orientation]

    assert bounds.x >= SIDE_MARGIN_PX and bounds.right <= width - SIDE_MARGIN_PX
    assert bounds.y >= branding.logo_bottom(width, height)
    assert bounds.bottom <= height - branding.footer_height(width, height)


@pytest.mark.parametrize(("name", "orientation"), CASES)
def test_nothing_but_the_diagram_is_painted_in_the_body_of_the_frame(
    name, orientation, monkeypatch
):
    """Every pixel that differs from the empty background, between the logo band and the footer,
    belongs to the diagram: it is inside the layout's bounds (and its soft shadow), so nothing is
    clipped away, doubled or drawn over the chrome."""
    frame, layout, bounds = _draw(name, orientation, monkeypatch)
    assert layout is not None
    width, height = SIZES[orientation]
    empty = np.asarray(background(width, height).convert("RGB")).astype(int)
    drawn = np.abs(np.asarray(frame.convert("RGB")).astype(int) - empty).max(axis=2) > 0
    top = branding.logo_bottom(width, height)
    bottom = height - branding.footer_height(width, height)
    ys, xs = np.nonzero(drawn[top:bottom, :])
    assert xs.size, "the diagram painted nothing"

    b = bounds
    assert xs.min() >= b.x - SHADOW_PX and xs.max() <= b.right + SHADOW_PX
    assert ys.min() + top >= b.y - SHADOW_PX and ys.max() + top <= b.bottom + SHADOW_PX
    # and a clear gap above the footer, at least a quarter of the footer's own height
    assert bottom - (ys.max() + top) >= branding.footer_height(width, height) // 4


@pytest.mark.parametrize(("name", "orientation"), CASES)
def test_every_label_is_readable_at_the_production_size(name, orientation, monkeypatch):
    _frame, layout, bounds = _draw(name, orientation, monkeypatch)
    assert layout is not None
    sizes = [text.size for box in layout.boxes for text in box.texts]
    assert sizes and min(sizes) >= MIN_TEXT_PX, sizes


@pytest.mark.parametrize("name", sorted(REAL_SCENES))
def test_horizontal_is_rows_of_siblings_and_vertical_is_an_indented_outline(name, monkeypatch):
    nodes = REAL_SCENES[name]["illustration"]["visual"]["nodes"]
    depth: list[int] = []
    for node in nodes:
        parent = node.get("parent")
        depth.append(0 if parent is None else depth[parent] + 1)

    _f, across, _b = _draw(name, "horizontal", monkeypatch)
    _f, down, _b = _draw(name, "vertical", monkeypatch)
    assert across is not None and down is not None

    # Horizontal: every level is one row, and a parent sits centred over its children.
    rows: dict[int, set[int]] = {}
    for box, level in zip(across.boxes, depth, strict=True):
        rows.setdefault(level, set()).add(box.rect.y)
    assert all(len(ys) == 1 for ys in rows.values()), rows
    for index, _node in enumerate(nodes):
        children = [across.boxes[i].rect for i, n in enumerate(nodes) if n.get("parent") == index]
        if children:
            middle = (min(c.x for c in children) + max(c.right for c in children)) // 2
            assert abs(across.boxes[index].rect.cx - middle) <= 2

    # Vertical: one column, reading downwards, each level indented further than its parent.
    ys = [box.rect.y for box in down.boxes]
    assert ys == sorted(ys) and len(set(ys)) == len(ys)
    for index, node in enumerate(nodes):
        parent = node.get("parent")
        if parent is not None:
            assert down.boxes[index].rect.x > down.boxes[parent].rect.x
