"""Draw one frame of every scene template, in both orientations, with the company branding - and
check that no scene content reaches the logo or the footer. DEVELOPMENT ONLY; no FFmpeg needed.

    uv run python scripts/preview_branding.py            # writes var/samples/branding/*.png

For each frame it reports the content's bounding box (pixels that differ from the background, the
logo plate excluded) against the logo's bottom edge and the footer's highest point, and exits
non-zero if any template overlaps either. The PNGs are there to be looked at.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from edutoon.domain.storyboard_template import TEMPLATES
from edutoon.providers.renderer import branding
from edutoon.providers.renderer.compositor import SceneCompositor, background
from tests.render_helpers import scene_content
from tests.visual_corpus import valid_examples

SIZES = {"horizontal": (1280, 720), "vertical": (720, 1280)}


def main() -> int:
    out = Path("var/samples/branding")
    out.mkdir(parents=True, exist_ok=True)
    visual = dict(valid_examples())
    failures = 0
    cases = [
        (template, scene_content(template, "Portfolio management services"))
        for template in sorted(TEMPLATES)
    ]
    for kind, spec in list(visual.items())[:3]:
        content = scene_content("labelled_diagram", "Portfolio management services")
        content = {**content, "illustration": {**content.get("illustration", {}), "visual": spec}}
        cases.append((f"labelled_diagram+{kind}", content))
    for orientation, (width, height) in SIZES.items():
        logo_x, logo_y = branding.logo_position(width, height)
        plate = branding.logo_plate(width, height)
        logo_bottom = logo_y + plate.height
        footer_top = height - branding.footer_height(width, height)
        bg = np.asarray(background(width, height))
        for name, content in cases:
            template = name.split("+")[0]
            compositor = SceneCompositor(
                template=template,
                content=content,
                orientation=orientation,
                width=width,
                height=height,
                duration_ms=8_000,
            )
            frame = compositor.frame(7_000)
            frame.save(out / f"{orientation}-{name}.png")
            pixels = np.asarray(frame)
            changed = np.any(pixels != bg, axis=2)
            changed[logo_y : logo_y + plate.height, logo_x : logo_x + plate.width] = False
            ys, xs = np.nonzero(changed)
            if ys.size == 0:
                print(f"{orientation:10} {name:40} BLANK")
                failures += 1
                continue
            top, bottom = int(ys.min()), int(ys.max())
            clear_of_logo = top >= logo_bottom or int(xs.max()) < logo_x
            clear_of_footer = bottom < footer_top
            ok = clear_of_logo and clear_of_footer
            failures += 0 if ok else 1
            print(
                f"{orientation:10} {name:40} content y {top}-{bottom} (logo ends {logo_bottom}, "
                f"footer starts {footer_top}) scale {compositor.box.scale:.3f} "
                f"{'ok' if ok else 'OVERLAP'}"
            )
    print(f"frames in {out}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
