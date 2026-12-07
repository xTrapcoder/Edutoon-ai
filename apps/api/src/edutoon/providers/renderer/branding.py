"""The company branding baked into every rendered frame: the ZUARI FINSERV logo at the top right
and a curved blue / red / lime footer (2026-10-27).

**The logo is the supplied file itself** (``assets/brand/zuari-finserv-logo.jpg``, byte for byte as
the owner sent it, SHA-256 :data:`LOGO_SHA256`). Nothing is redrawn, recoloured or cropped into the
mark: the JPEG's own white surround is trimmed to the box that holds every non-white pixel (plus a
little padding) - measured on this file, every pixel outside that box is white JPEG noise (lowest
channel 236) - and the result is scaled with its aspect ratio kept and set on a white plate of the
same white as its own background, so it is legible on any scene. Like a news channel's watermark,
it sits in a fixed safe margin at the top right of every frame, at full opacity, outside the scene
fades.

**The footer** is drawn here, not copied: three ribbons in the brand's blue, red and lime, after
the owner's wave reference (blue high on the left, a red band through the middle, lime rising to
the right), but slimmer, so the lesson keeps the frame. It is part of the shared background, so it
stays put through every fade and cut.

**Content never touches either.** :func:`content_box` gives the scale and offset at which a scene's
own layout is drawn so that its top margin clears the logo and its bottom margin clears the footer.
The scene is laid out natively at that size (crisp text, nothing resampled).

Every size here is derived from the frame, so 1920x1080, 1080x1920 and the half-size preview all
match. Changing anything that alters pixels means bumping ``domain.render.RENDERER_VERSION``; a test
holds that constant to the logo file's digest.
"""

from __future__ import annotations

import hashlib
import math
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

LOGO_PATH = Path(__file__).parent / "assets" / "brand" / "zuari-finserv-logo.jpg"
LOGO_SHA256 = "ed47c275d675df1e43be2f0335e37f6f828f8a658151a451f2acd33d841a148f"

# Sampled from the supplied wave reference (the logo uses the same three hues, darker).
BRAND_BLUE = (0, 52, 137)
BRAND_BLUE_DEEP = (0, 33, 96)
BRAND_RED = (231, 9, 24)
BRAND_RED_DEEP = (178, 4, 16)
BRAND_LIME = (144, 196, 3)
BRAND_LIME_LIGHT = (196, 232, 32)

# Proportions, as fractions of the frame's short side.
LOGO_HEIGHT = 0.068  # the mark itself (the plate adds its padding)
LOGO_MARGIN = 0.028  # from the top and right edges
PLATE_PAD = 0.012
# The footer's ribbons, after the reference's profile at about half its height: blue highest at the
# left edge, a red band peaking through the middle, lime highest at the right edge (fractions of the
# short side), and where along the width (0 to 1) each ribbon starts or ends.
FOOTER_LEFT = 0.082
FOOTER_RED = 0.050
FOOTER_RIGHT = 0.110
BLUE_END = 0.68
RED_START, RED_END = 0.18, 0.94
LIME_START = 0.46
# Room left between the content and the logo above it or the footer below it.
CONTENT_GAP = 0.012

_WHITE_THRESHOLD = 235  # a pixel with every channel at or above this is the JPEG's white
_SUPERSAMPLE = 4

_lock = threading.Lock()
_logo_cache: dict[int, Image.Image] = {}
_footer_cache: dict[tuple[int, int], Image.Image] = {}


def logo_file_digest() -> str:
    return hashlib.sha256(LOGO_PATH.read_bytes()).hexdigest()


def _trimmed_logo() -> Image.Image:
    """The supplied logo with only its white surround trimmed (a small white padding kept)."""
    source = Image.open(LOGO_PATH).convert("RGB")
    width, height = source.size
    ink = np.asarray(source).min(axis=2) < _WHITE_THRESHOLD
    ys, xs = np.nonzero(ink)
    if xs.size == 0:
        return source
    pad = max(2, round(min(width, height) * 0.02))
    box = (
        max(0, int(xs.min()) - pad),
        max(0, int(ys.min()) - pad),
        min(width, int(xs.max()) + 1 + pad),
        min(height, int(ys.max()) + 1 + pad),
    )
    return source.crop(box)


def short_side(width: int, height: int) -> int:
    return min(width, height)


def logo_plate(width: int, height: int) -> Image.Image:
    """The logo on its white plate (RGBA, with a soft shadow), sized for a ``width``x``height``
    frame. Cached per size."""
    side = short_side(width, height)
    with _lock:
        cached = _logo_cache.get(side)
        if cached is not None:
            return cached
        logo = _trimmed_logo()
        mark_h = max(8, round(side * LOGO_HEIGHT))
        mark_w = max(8, round(logo.width * mark_h / logo.height))
        mark = logo.resize((mark_w, mark_h), Image.Resampling.LANCZOS)
        pad = max(3, round(side * PLATE_PAD))
        shadow = max(2, round(side * 0.006))
        plate_w, plate_h = mark_w + 2 * pad, mark_h + 2 * pad
        image = Image.new("RGBA", (plate_w + 2 * shadow, plate_h + 2 * shadow), (0, 0, 0, 0))
        shade = Image.new("L", image.size, 0)
        radius = max(3, round(pad * 0.9))
        ImageDraw.Draw(shade).rounded_rectangle(
            (shadow, shadow + 1, shadow + plate_w, shadow + plate_h + 1), radius, fill=70
        )
        shade = shade.filter(ImageFilter.GaussianBlur(shadow * 0.8))
        image.putalpha(shade)
        plate = Image.new("RGBA", (plate_w, plate_h), (0, 0, 0, 0))
        ImageDraw.Draw(plate).rounded_rectangle(
            (0, 0, plate_w - 1, plate_h - 1),
            radius,
            fill=(255, 255, 255, 255),
            outline=(226, 230, 240, 255),
        )
        plate.paste(mark, (pad, pad))
        image.alpha_composite(plate, (shadow, shadow))
        _logo_cache[side] = image
        return image


def logo_position(width: int, height: int) -> tuple[int, int]:
    """Where the plate's top-left corner goes: a fixed safe margin from the top and right edges."""
    plate = logo_plate(width, height)
    margin = round(short_side(width, height) * LOGO_MARGIN)
    return width - margin - plate.width, max(0, margin - round(short_side(width, height) * 0.006))


def logo_bottom(width: int, height: int) -> int:
    _, y = logo_position(width, height)
    return y + logo_plate(width, height).height


def _blue_lift(t: float) -> float:
    """The blue ribbon's top edge above the bottom, as a fraction of the short side, at ``t`` (0 at
    the frame's left edge, 1 at its right): highest at the left, easing down to the baseline."""
    if t >= BLUE_END:
        return 0.0
    return FOOTER_LEFT * (0.5 + 0.5 * math.cos(math.pi * t / BLUE_END))


def _red_lift(t: float) -> float:
    """The red band: a low hump through the middle, rising out of the blue and into the lime."""
    if not RED_START < t < RED_END:
        return 0.0
    u = (t - RED_START) / (RED_END - RED_START)
    return FOOTER_RED * float(math.sin(math.pi * u) ** 0.8)


def _lime_lift(t: float) -> float:
    """The lime ribbon: from the baseline past the middle, rising to its highest at the right."""
    if t <= LIME_START:
        return 0.0
    u = (t - LIME_START) / (1 - LIME_START)
    return FOOTER_RIGHT * float(u**1.8)


def footer_height(width: int, height: int) -> int:
    """The footer's tallest point above the bottom of the frame (its right edge), in pixels."""
    return math.ceil(short_side(width, height) * max(FOOTER_RIGHT, FOOTER_LEFT, FOOTER_RED))


def _gradient(
    size: tuple[int, int], top: tuple[int, int, int], bottom: tuple[int, int, int]
) -> Image.Image:
    width, height = size
    ramp = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None, None]
    column = np.array(top, np.float32) + (np.array(bottom, np.float32) - np.array(top)) * ramp
    rgb = np.broadcast_to(column, (height, width, 3)).round().astype(np.uint8)
    return Image.fromarray(np.ascontiguousarray(rgb), "RGB").convert("RGBA")


def footer(width: int, height: int) -> Image.Image:
    """The curved three-colour footer for a ``width``x``height`` frame (RGBA, transparent above
    it), drawn at 4x and reduced so every edge is smooth. Each ribbon's edge meets the baseline
    smoothly and each is shaded only within its own shape. Cached per size."""
    with _lock:
        cached = _footer_cache.get((width, height))
        if cached is not None:
            return cached
        side = short_side(width, height)
        band = footer_height(width, height) + 2
        k = _SUPERSAMPLE
        w, h = width * k, band * k
        steps = 240
        image = Image.new("RGBA", (w, h), (0, 0, 0, 0))

        def outline(lift: Callable[[float], float]) -> list[tuple[float, float]]:
            return [(w * i / steps, h - lift(i / steps) * side * k) for i in range(steps + 1)]

        stroke = max(1, round(side * 0.0022 * k))
        ribbons = (
            (_red_lift, BRAND_RED, BRAND_RED_DEEP, None),
            (_blue_lift, BRAND_BLUE, BRAND_BLUE_DEEP, (255, 255, 255, 120)),
            (_lime_lift, BRAND_LIME_LIGHT, BRAND_LIME, (230, 248, 120, 255)),
        )
        for lift, top_colour, bottom_colour, highlight in ribbons:
            edge = outline(lift)
            mask = Image.new("L", (w, h), 0)
            ImageDraw.Draw(mask).polygon([*edge, (w, h), (0, h)], fill=255)
            image.paste(_gradient((w, h), top_colour, bottom_colour), (0, 0), mask)
            if highlight is not None:
                crest = [point for point in edge if point[1] < h - stroke]
                if len(crest) > 1:
                    ImageDraw.Draw(image).line(crest, fill=highlight, width=stroke)
        reduced = image.resize((width, band), Image.Resampling.LANCZOS)
        _footer_cache[(width, height)] = reduced
        return reduced


@dataclass(frozen=True, slots=True)
class ContentBox:
    """Where a scene's own layout goes: drawn at ``width``x``height`` and placed at ``(x, y)``."""

    x: int
    y: int
    width: int
    height: int
    scale: float


def content_box(width: int, height: int, *, top_margin: int, bottom_margin: int) -> ContentBox:
    """The largest box, with the frame's aspect ratio and centred across, in which a scene laid out
    with empty margins of ``top_margin`` / ``bottom_margin`` pixels (at full size) keeps its
    content below the logo and above the footer. ``scale`` is 1 when nothing needs to move."""
    gap = round(short_side(width, height) * CONTENT_GAP)
    top = logo_bottom(width, height) + gap
    bottom = footer_height(width, height) + gap
    needed = height - top_margin - bottom_margin
    room = height - top - bottom
    scale = min(1.0, room / needed) if needed > 0 else 1.0
    box_w, box_h = round(width * scale), round(height * scale)
    lowest = top - round(top_margin * scale)
    highest = height - bottom - box_h + round(bottom_margin * scale)
    y = max(0, min(max(lowest, (lowest + highest) // 2), height - box_h))
    return ContentBox(x=(width - box_w) // 2, y=y, width=box_w, height=box_h, scale=scale)
