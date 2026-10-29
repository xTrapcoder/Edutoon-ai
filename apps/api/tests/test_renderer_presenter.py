"""The presenter (``providers.renderer.presenter``, ``RENDER_PRESENTER_ENABLED``): opt-in, beside
the content and never over it, part of a chunk's fingerprint only when it is on."""

from __future__ import annotations

import numpy as np
import pytest

from edutoon.domain import render as render_domain
from edutoon.domain.storyboard_template import TEMPLATES
from edutoon.providers.renderer import branding
from edutoon.providers.renderer import presenter as presenter_drawing
from edutoon.providers.renderer.compositor import SceneCompositor, background
from tests.render_helpers import scene_content

W, H = 1280, 720


def _compositor(template: str, *, presenter: bool, orientation: str = "horizontal"):
    width, height = (W, H) if orientation == "horizontal" else (H, W)
    return SceneCompositor(
        template=template,
        content=scene_content(template, "Taxation in PMS"),
        orientation=orientation,
        width=width,
        height=height,
        duration_ms=3_000,
        presenter=render_domain.PRESENTER_DRAWING if presenter else None,
        badge="3. Taxation in PMS",
    )


def test_it_points_while_content_comes_in_then_rests_and_blinks() -> None:
    assert presenter_drawing.pose_at(0)[0] == "rest"
    assert presenter_drawing.pose_at(1_000)[0] == "point"
    assert presenter_drawing.pose_at(2_500)[0] == "rest"
    blinks = [t for t in range(0, 8_000, 10) if presenter_drawing.pose_at(t)[1]]
    assert blinks and len(blinks) < 40  # brief, now and then


def test_a_chunks_fingerprint_changes_only_when_the_presenter_is_on() -> None:
    common = dict(
        template="bullet_points",
        content=scene_content("bullet_points", "Tax"),
        duration_ms=3_000,
        orientation="horizontal",
        quality="high",
        encoder="libx264",
    )
    plain = render_domain.chunk_fingerprint(**common)  # type: ignore[arg-type]
    assert plain == render_domain.chunk_fingerprint(**common, presenter=None)  # type: ignore[arg-type]
    assert plain != render_domain.chunk_fingerprint(
        **common,  # type: ignore[arg-type]
        presenter=render_domain.PRESENTER_DRAWING,
    )


@pytest.mark.parametrize("template", sorted(TEMPLATES))
def test_no_content_is_drawn_in_the_presenters_gutter(template: str) -> None:
    compositor = _compositor(template, presenter=True)
    gutter_x = W - presenter_drawing.gutter_width(W, H)
    assert compositor.box.x + compositor.box.width <= gutter_x
    for layer in compositor.layers:
        if layer.y < branding.logo_bottom(W, H):
            continue  # the topic badge, level with the logo
        assert layer.x + layer.rgb.width <= gutter_x, template


def test_the_figure_is_in_the_frame_beside_the_content_and_above_the_footer() -> None:
    compositor = _compositor("bullet_points", presenter=True)
    frame = np.asarray(compositor.frame(1_000).convert("RGB"), dtype=np.int16)
    plain = np.asarray(background(W, H).convert("RGB"), dtype=np.int16)
    x, y = presenter_drawing.position(W, H)
    fw, fh = presenter_drawing.figure_size(W, H)
    drawn = np.abs(frame - plain).sum(axis=2)[y : y + fh, x : x + fw] > 24
    assert drawn.mean() > 0.2
    assert y + fh <= H - branding.footer_height(W, H)


def test_the_pose_is_part_of_the_frame_state_so_it_is_redrawn() -> None:
    compositor = _compositor("title_card", presenter=True)
    assert compositor.state_key(2_900) != compositor.state_key(1_000)
    assert compositor.frame(1_000).tobytes() != compositor.frame(2_900).tobytes()


def test_without_the_presenter_the_layout_is_not_narrowed() -> None:
    off = _compositor("title_card", presenter=False)
    assert off.presenter is False
    assert off.box.width > W - presenter_drawing.gutter_width(W, H)


def test_portrait_video_never_has_a_presenter() -> None:
    compositor = _compositor("title_card", presenter=True, orientation="vertical")
    assert compositor.presenter is False
    plain = _compositor("title_card", presenter=False, orientation="vertical")
    assert compositor.frame(1_000).tobytes() == plain.frame(1_000).tobytes()
