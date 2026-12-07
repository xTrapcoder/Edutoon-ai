"""The company branding in every rendered frame (``providers.renderer.branding``)."""

from __future__ import annotations

import hashlib

import numpy as np
import pytest
from PIL import Image

from edutoon.domain import render as render_domain
from edutoon.domain.storyboard_template import TEMPLATES
from edutoon.providers.renderer import branding
from edutoon.providers.renderer.compositor import SceneCompositor, background, empty_frame
from tests.render_helpers import scene_content

SIZES = {
    ("horizontal", "high"): (1920, 1080),
    ("vertical", "high"): (1080, 1920),
    ("horizontal", "low"): (960, 540),
    ("vertical", "low"): (540, 960),
}
DURATION_MS = 6_000


def _compositor(template: str, orientation: str, size: tuple[int, int]) -> SceneCompositor:
    return SceneCompositor(
        template=template,
        content=scene_content(template, "Portfolio management services"),
        orientation=orientation,
        width=size[0],
        height=size[1],
        duration_ms=DURATION_MS,
    )


def test_the_logo_is_the_supplied_file_and_the_renderer_version_names_it():
    digest = hashlib.sha256(branding.LOGO_PATH.read_bytes()).hexdigest()
    assert digest == branding.LOGO_SHA256
    # Replacing the logo must invalidate every cached chunk: the version carries the digest.
    assert render_domain.RENDERER_VERSION.endswith(f"+zuari-{digest[:8]}")


def test_only_white_is_trimmed_from_the_supplied_logo():
    source = np.asarray(Image.open(branding.LOGO_PATH).convert("RGB"))
    ink = source.min(axis=2) < 235
    ys, xs = np.nonzero(ink)
    outside = np.ones(ink.shape, bool)
    outside[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1] = False
    assert source[outside].min() >= 230  # nothing but the JPEG's white is ever cut away
    trimmed = branding._trimmed_logo()
    assert trimmed.width >= xs.max() - xs.min() + 1 and trimmed.height >= ys.max() - ys.min() + 1


@pytest.mark.parametrize(("orientation", "quality"), sorted(SIZES))
def test_the_logo_keeps_its_aspect_ratio_and_sits_top_right_inside_a_margin(orientation, quality):
    width, height = SIZES[(orientation, quality)]
    plate = branding.logo_plate(width, height)
    x, y = branding.logo_position(width, height)
    trimmed = branding._trimmed_logo()
    assert x + plate.width < width and y >= 0  # inside the frame, never clipped
    assert x > width / 2 and y + plate.height < height / 4  # top right
    # The mark on the plate has the trimmed logo's own proportions (to a pixel of rounding).
    pad = max(3, round(min(width, height) * branding.PLATE_PAD))
    shadow = max(2, round(min(width, height) * 0.006))
    mark_w = plate.width - 2 * shadow - 2 * pad
    mark_h = plate.height - 2 * shadow - 2 * pad
    assert abs(mark_w / mark_h - trimmed.width / trimmed.height) < 0.05


@pytest.mark.parametrize(("orientation", "quality"), sorted(SIZES))
@pytest.mark.parametrize("template", sorted(TEMPLATES))
def test_the_logo_is_in_every_frame_unchanged_even_while_a_scene_fades(
    template, orientation, quality
):
    size = SIZES[(orientation, quality)]
    compositor = _compositor(template, orientation, size)
    x, y = branding.logo_position(*size)
    plate = branding.logo_plate(*size)
    reference = np.asarray(empty_frame(*size))[y : y + plate.height, x : x + plate.width]
    for t in (0, 120, DURATION_MS / 2, DURATION_MS - 100, DURATION_MS):
        frame = np.asarray(compositor.frame(float(t)))
        assert np.array_equal(frame[y : y + plate.height, x : x + plate.width], reference), t


@pytest.mark.parametrize(("orientation", "quality"), sorted(SIZES))
def test_the_footer_is_in_the_shared_background_in_all_three_brand_colours(orientation, quality):
    width, height = SIZES[(orientation, quality)]
    band = np.asarray(background(width, height))[height - branding.footer_height(width, height) :]
    pixels = band.reshape(-1, 3).astype(int)

    def near(colour: tuple[int, int, int]) -> bool:
        return bool((np.abs(pixels - np.array(colour)).sum(axis=1) < 90).any())

    assert near(branding.BRAND_BLUE) and near(branding.BRAND_RED) and near(branding.BRAND_LIME)


@pytest.mark.parametrize(("orientation", "quality"), sorted(SIZES))
@pytest.mark.parametrize("template", sorted(TEMPLATES))
def test_no_scene_content_reaches_the_logo_or_the_footer(template, orientation, quality):
    width, height = SIZES[(orientation, quality)]
    compositor = _compositor(template, orientation, (width, height))
    empty = np.asarray(empty_frame(width, height))
    x, y = branding.logo_position(width, height)
    plate = branding.logo_plate(width, height)
    footer_top = height - branding.footer_height(width, height)
    frame = np.asarray(compositor.frame(DURATION_MS * 0.8))
    changed = np.any(frame != empty, axis=2)
    assert not changed[y : y + plate.height, x : x + plate.width].any()
    assert not changed[footer_top:].any()


def test_each_topic_is_numbered_in_the_order_the_lesson_reaches_it():
    badges = render_domain.topic_badges(
        ["a", "b", "a", None, "c", "d"],
        {"a": "Introduction", "b": "Taxation in PMS", "c": "", "d": "x " * 40},
    )
    assert badges["a"] == "1. Introduction"
    assert badges["b"] == "2. Taxation in PMS"
    assert "c" not in badges  # no title, no badge
    assert badges["d"].startswith("3. ") and badges["d"].endswith("…")
    assert len(badges["d"]) <= render_domain.TOPIC_BADGE_MAX_CHARS + 3


def test_a_badge_is_part_of_the_chunk_fingerprint_and_its_absence_changes_nothing():
    common = dict(
        template="title_card",
        content={"title": "T"},
        duration_ms=6000,
        orientation="horizontal",
        quality="high",
        encoder="libx264",
    )
    plain = render_domain.chunk_fingerprint(**common)
    assert render_domain.chunk_fingerprint(**common, badge=None) == plain
    assert render_domain.chunk_fingerprint(**common, badge="1. Intro") != plain
    assert render_domain.chunk_fingerprint(**common, badge="1. Intro") != (
        render_domain.chunk_fingerprint(**common, badge="2. Intro")
    )


@pytest.mark.parametrize(("orientation", "quality"), sorted(SIZES))
def test_the_badge_sits_top_left_clear_of_the_logo_and_the_content(orientation, quality):
    width, height = SIZES[(orientation, quality)]
    plain = _compositor("bullet_points", orientation, (width, height))
    badged = SceneCompositor(
        template="bullet_points",
        content=scene_content("bullet_points", "Portfolio management services"),
        orientation=orientation,
        width=width,
        height=height,
        duration_ms=DURATION_MS,
        badge="12. A rather long topic title that has to fit beside the logo",
    )
    a, b = np.asarray(plain.frame(4000)), np.asarray(badged.frame(4000))
    ys, xs = np.nonzero(np.any(a != b, axis=2))
    logo_x, _ = branding.logo_position(width, height)
    assert xs.size > 0
    assert xs.max() < logo_x  # never under the logo
    assert ys.max() < plain.box.y + round(plain.box.height * 0.1)  # in the band above the content


# --- No black band at the bottom of a frame (2026-10-31) ---------------------------------------
# A reviewer saw "a large black area at the bottom" of a played video. Decoding the file showed
# none: the footer's left end is the brand's deep navy (0, 33, 96), and the browser's player
# controls draw a dark gradient over exactly that strip. These tests pin what the renderer itself
# produces - every row of a frame carries brand or content colour, nothing is letterboxed - so a
# real black band (a mis-sized plate, a footer drawn on black) is caught here, not by eye.

NEAR_BLACK = 18  # every channel at or below this is "black" to a viewer


def black_rows(frame: np.ndarray) -> list[int]:
    """Rows in which every pixel is near-black: a letterbox bar or an undrawn strip."""
    return [int(y) for y in np.nonzero((frame.max(axis=2) <= NEAR_BLACK).all(axis=1))[0]]


@pytest.mark.parametrize(("orientation", "quality"), sorted(SIZES))
@pytest.mark.parametrize("template", sorted(TEMPLATES))
def test_a_rendered_frame_has_no_black_band_at_any_moment(template, orientation, quality):
    width, height = SIZES[(orientation, quality)]
    compositor = _compositor(template, orientation, (width, height))
    for t in (0, 120, DURATION_MS / 2, DURATION_MS - 100, DURATION_MS):
        frame = np.asarray(compositor.frame(float(t)))
        assert frame.shape == (height, width, 3)
        assert black_rows(frame) == [], (template, t)
        # The bottom row is the footer's own colour, never an undrawn (black or transparent) edge.
        assert frame[-1].max(axis=1).min() > NEAR_BLACK, (template, t)


@pytest.mark.parametrize(("orientation", "quality"), sorted(SIZES))
def test_the_dark_footer_is_only_the_brand_navy_and_never_taller_than_the_footer(
    orientation, quality
):
    width, height = SIZES[(orientation, quality)]
    frame = np.asarray(background(width, height)).astype(int)
    footer_top = height - branding.footer_height(width, height)
    dark = frame.max(axis=2) < 140  # the navy ribbon is the only dark thing the footer draws
    assert not dark[:footer_top].any()  # nothing dark above the footer (no band, no letterbox)
    assert frame.max(axis=2).min() > NEAR_BLACK  # the darkest pixel of the footer is navy
    assert dark[footer_top:].sum() / dark[footer_top:].size < 0.4  # a ribbon, not a slab
