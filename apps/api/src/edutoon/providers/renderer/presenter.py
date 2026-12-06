"""The presenter: a small teacher figure beside the content, drawn by code (no image asset).

Opt-in (``RENDER_PRESENTER_ENABLED``, off by default) and for landscape video only. Why drawn rather
than an asset: no licensed, consistent character set is available locally, and a figure drawn from
shapes is the same in every scene and every video, scales to any frame size and carries no
third-party terms. What it does, deliberately little:

- it stands in a gutter of its own at the right, above the footer - the scene's content is laid out
  in a narrower box beside it (``SceneCompositor``), so it never covers anything;
- it **points** toward the content while a scene's content comes in (:data:`POINT_FROM_MS` to
  :data:`POINT_UNTIL_MS` of each scene), then rests - the one gesture that helps a viewer look at
  what is new;
- it **blinks** now and then, so it does not look frozen;
- its **mouth moves with the narration**: closed in pauses, opening further the louder the voice
  (``domain.mouth_track`` - one of four shapes per 40 ms, from the segment's own audio).

The mouth is *speech-timed*, **not phoneme lip-sync**: it does not form the sounds being said, and
nothing in the product calls it lip-sync. The figure does not act out content either; those are the
documented limits. Every pose is a pure function of the scene-local time and the chunk's mouth
shapes, so a chunk's frames depend only on its fingerprint inputs
(``domain.render.PRESENTER_DRAWING`` and the narration's own content hash).
"""

from __future__ import annotations

from typing import Final, Literal

from PIL import Image, ImageDraw

from edutoon.providers.renderer import branding

Pose = Literal["rest", "point"]

POINT_FROM_MS: Final = 250
POINT_UNTIL_MS: Final = 2_200
BLINK_EVERY_MS: Final = 3_700
BLINK_FOR_MS: Final = 130

HEIGHT_SHARE: Final = 0.50
"""The figure's height, as a share of the frame's height."""
ASPECT: Final = 0.56
"""The figure's width as a share of its height."""
GUTTER_PAD: Final = 0.012
"""Space either side of the figure in its gutter, as a share of the frame's width."""

_SUPERSAMPLE: Final = 4
SKIN = (176, 118, 84, 255)
SKIN_SHADE = (150, 98, 70, 255)
HAIR = (38, 30, 28, 255)
JACKET = (*branding.BRAND_BLUE, 255)
JACKET_DEEP = (*branding.BRAND_BLUE_DEEP, 255)
SHIRT = (250, 250, 248, 255)
ACCENT = (*branding.BRAND_RED, 255)
INK = (34, 28, 26, 255)

MOUTH_INSIDE = (96, 30, 36, 255)
TONGUE = (196, 82, 88, 255)
# The open mouth's (half width, half height) for shapes 1 to 3, as shares of the figure's width and
# height; shape 0 is the closed smile.
_MOUTH_OPEN: Final = {1: (0.028, 0.009), 2: (0.036, 0.018), 3: (0.042, 0.027)}
_MOUTH_CENTRE: Final = (0.53, 0.252)

_cache: dict[tuple[int, Pose, bool, int | None], Image.Image] = {}


def figure_size(frame_width: int, frame_height: int) -> tuple[int, int]:
    """The figure's (width, height) in a frame of this size."""
    height = round(frame_height * HEIGHT_SHARE)
    return round(height * ASPECT), height


def gutter_width(frame_width: int, frame_height: int) -> int:
    """The width kept free at the right of a landscape frame for the figure."""
    width, _ = figure_size(frame_width, frame_height)
    return width + 2 * round(frame_width * GUTTER_PAD)


def position(frame_width: int, frame_height: int) -> tuple[int, int]:
    """Where the figure's top-left corner goes: centred in its gutter, standing on the footer."""
    width, height = figure_size(frame_width, frame_height)
    gutter = gutter_width(frame_width, frame_height)
    x = frame_width - gutter + (gutter - width) // 2
    y = frame_height - branding.footer_height(frame_width, frame_height) - height
    return x, max(0, y)


def pose_at(t_ms: float) -> tuple[Pose, bool]:
    """The pose and whether the eyes are closed, ``t_ms`` into a scene."""
    pose: Pose = "point" if POINT_FROM_MS <= t_ms < POINT_UNTIL_MS else "rest"
    blink = (t_ms % BLINK_EVERY_MS) >= BLINK_EVERY_MS - BLINK_FOR_MS
    return pose, blink


def figure(height: int, pose: Pose, blink: bool, mouth: int | None = None) -> Image.Image:
    """The figure, ``height`` pixels tall, as an RGBA image on transparency (cached).

    ``mouth`` is the narration-timed shape (``domain.mouth_track``): ``0`` closed, ``1`` to ``3``
    open further; ``None`` is a figure with no narration to follow (the closed smile)."""
    key = (height, pose, blink, mouth)
    cached = _cache.get(key)
    if cached is not None:
        return cached
    s = _SUPERSAMPLE
    h = height * s
    w = round(height * ASPECT) * s
    image = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    def box(x0: float, y0: float, x1: float, y1: float) -> tuple[int, int, int, int]:
        return round(x0 * w), round(y0 * h), round(x1 * w), round(y1 * h)

    def limb(points: list[tuple[float, float]], width: float, fill: tuple[int, ...]) -> None:
        draw.line([(x * w, y * h) for x, y in points], fill=fill, width=round(width * w))
        for x, y in (points[0], points[-1]):
            r = width * w / 2
            draw.ellipse((x * w - r, y * h - r, x * w + r, y * h + r), fill=fill)

    # Body: a blazer over a white shirt with a red accent at the collar.
    draw.rounded_rectangle(box(0.22, 0.36, 0.86, 1.04), radius=round(0.16 * w), fill=JACKET)
    draw.polygon([(0.54 * w, 0.37 * h), (0.42 * w, 0.37 * h), (0.54 * w, 0.58 * h)], fill=SHIRT)
    draw.polygon([(0.54 * w, 0.37 * h), (0.66 * w, 0.37 * h), (0.54 * w, 0.58 * h)], fill=SHIRT)
    draw.polygon(
        [(0.54 * w, 0.40 * h), (0.51 * w, 0.47 * h), (0.54 * w, 0.55 * h), (0.57 * w, 0.47 * h)],
        fill=ACCENT,
    )
    draw.line([(0.54 * w, 0.58 * h), (0.54 * w, 1.0 * h)], fill=JACKET_DEEP, width=max(1, s))
    # Neck and head.
    draw.rectangle(box(0.49, 0.30, 0.59, 0.38), fill=SKIN_SHADE)
    draw.ellipse(box(0.37, 0.07, 0.71, 0.33), fill=SKIN)
    draw.chord(box(0.35, 0.04, 0.73, 0.26), start=180, end=360, fill=HAIR)
    draw.ellipse(box(0.35, 0.10, 0.42, 0.22), fill=HAIR)
    # Eyes (closed while blinking) and a small smile, looking towards the content on the left.
    for eye_x in (0.47, 0.58):
        if blink:
            draw.line(
                [((eye_x - 0.025) * w, 0.195 * h), ((eye_x + 0.025) * w, 0.195 * h)],
                fill=INK,
                width=max(1, round(0.012 * w)),
            )
        else:
            draw.ellipse(box(eye_x - 0.022, 0.18, eye_x + 0.018, 0.21), fill=INK)
    if mouth in _MOUTH_OPEN:
        half_w, half_h = _MOUTH_OPEN[mouth]
        cx, cy = _MOUTH_CENTRE
        draw.ellipse(box(cx - half_w, cy - half_h, cx + half_w, cy + half_h), fill=MOUTH_INSIDE)
        if mouth >= 2:
            draw.ellipse(
                box(cx - half_w * 0.55, cy + half_h * 0.05, cx + half_w * 0.55, cy + half_h),
                fill=TONGUE,
            )
    else:
        draw.arc(
            box(0.47, 0.22, 0.59, 0.28),
            start=20,
            end=160,
            fill=INK,
            width=max(1, round(0.012 * w)),
        )
    # Arms: the far arm rests; the near arm rests or points up and to the left, at the content.
    limb([(0.80, 0.42), (0.84, 0.66), (0.80, 0.82)], 0.10, JACKET_DEEP)
    draw.ellipse(box(0.75, 0.78, 0.85, 0.86), fill=SKIN)
    if pose == "point":
        limb([(0.30, 0.43), (0.18, 0.37), (0.10, 0.29)], 0.10, JACKET_DEEP)
        draw.ellipse(box(0.05, 0.245, 0.14, 0.325), fill=SKIN)
        limb([(0.07, 0.27), (0.025, 0.25)], 0.03, SKIN)
    else:
        limb([(0.28, 0.42), (0.24, 0.66), (0.30, 0.82)], 0.10, JACKET_DEEP)
        draw.ellipse(box(0.25, 0.78, 0.35, 0.86), fill=SKIN)

    # A box filter: no overshoot, so no light halo where the figure meets transparency.
    result = image.reduce(s)
    _cache[key] = result
    return result
