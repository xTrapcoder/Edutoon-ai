"""Render a short sample video with the presenter on - DEVELOPMENT ONLY (needs FFmpeg).

    uv run python scripts/preview_presenter.py      # writes var/samples/presenter/

Renders one chunk per scene template through the real ``PillowFfmpegRenderer`` (landscape, high
quality, the presenter on), joins them into ``presenter-sample.mp4``, extracts a frame from each
scene while the presenter points and while it rests, and checks, for every template, that no scene
content falls inside the presenter's gutter (pixels that differ from the background there, the
figure itself excluded). Exits non-zero on any overlap.
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
from pathlib import Path

import numpy as np

from edutoon.domain import render as render_domain
from edutoon.domain.storyboard_template import TEMPLATES
from edutoon.providers.renderer import branding
from edutoon.providers.renderer import presenter as presenter_drawing
from edutoon.providers.renderer.base import ChunkSpec
from edutoon.providers.renderer.compositor import SceneCompositor, background
from edutoon.providers.renderer.engine import PillowFfmpegRenderer
from tests.render_helpers import scene_content

WIDTH, HEIGHT = 1280, 720
SCENE_MS = 3_000


def _gutter_overlap(template: str, content: dict[str, object]) -> int:
    """How many pixels of scene content (not the figure) fall in the presenter's gutter."""
    compositor = SceneCompositor(
        template=template,
        content=content,
        orientation="horizontal",
        width=WIDTH,
        height=HEIGHT,
        duration_ms=SCENE_MS,
        presenter=render_domain.PRESENTER_DRAWING,
        badge="3. Taxation in PMS",
    )
    frame = np.asarray(compositor.frame(SCENE_MS - 400).convert("RGB"), dtype=np.int16)
    plain = np.asarray(background(WIDTH, HEIGHT).convert("RGB"), dtype=np.int16)
    gutter_x = WIDTH - presenter_drawing.gutter_width(WIDTH, HEIGHT)
    fx, fy = presenter_drawing.position(WIDTH, HEIGHT)
    fw, fh = presenter_drawing.figure_size(WIDTH, HEIGHT)
    changed = np.abs(frame - plain).sum(axis=2) > 24
    changed[fy : fy + fh, fx : fx + fw] = False  # the figure itself
    changed[: branding.logo_bottom(WIDTH, HEIGHT) + 24, :] = False  # the logo plate and its shadow
    return int(changed[:, gutter_x:].sum())


async def main() -> int:
    out = Path("var/samples/presenter")
    out.mkdir(parents=True, exist_ok=True)
    renderer = PillowFfmpegRenderer()
    profile = render_domain.profile_for("high")
    parts: list[Path] = []
    failures = 0
    for template in sorted(TEMPLATES):
        content = scene_content(template, "Taxation in PMS")
        overlap = _gutter_overlap(template, content)
        status = "ok" if overlap == 0 else f"OVERLAP {overlap} px"
        failures += overlap != 0
        print(f"{template:22} gutter: {status}")
        dest = out / f"{template}.mp4"
        await renderer.render_chunk(
            ChunkSpec(
                template=template,
                content=content,
                orientation="horizontal",
                width=WIDTH,
                height=HEIGHT,
                fps=render_domain.FPS,
                duration_ms=SCENE_MS,
                canonical_frames=render_domain.canonical_frames(SCENE_MS, render_domain.FPS),
                encoder="libx264",
                profile=profile,
                badge="3. Taxation in PMS",
                presenter=render_domain.PRESENTER_DRAWING,
            ),
            dest,
        )
        parts.append(dest)
    listing = out / "parts.txt"
    listing.write_text("".join(f"file '{p.name}'\n" for p in parts), encoding="utf-8")
    sample = out / "presenter-sample.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(listing),
            "-c",
            "copy",
            str(sample),
        ],
        check=True,
    )
    for index, template in enumerate(sorted(TEMPLATES)):
        for label, at_ms in (("point", 1_000), ("rest", 2_700)):
            seconds = (index * SCENE_MS + at_ms) / 1000
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loglevel",
                    "error",
                    "-ss",
                    f"{seconds:.3f}",
                    "-i",
                    str(sample),
                    "-frames:v",
                    "1",
                    str(out / f"{template}-{label}.png"),
                ],
                check=True,
            )
    print(f"sample: {sample}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
