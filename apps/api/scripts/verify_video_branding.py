"""Check finished MP4s for the company branding and audio/video integrity - DEVELOPMENT ONLY.

    uv run python scripts/verify_video_branding.py VIDEO.mp4 [VIDEO.mp4 ...] [--frames DIR]

For each video, read with FFmpeg / ffprobe (nothing is trusted from the database):

- **logo**: at 5%, 25%, 50%, 75% and 95% of its length, the top-right logo area of the decoded
  frame is compared with the original logo plate as the renderer places it
  (``providers.renderer.branding``); a mean difference under :data:`LOGO_TOLERANCE` (H.264 noise)
  means the original logo is there, whole, at full opacity;
- **footer**: the same frames' bottom band against the rendered curved footer;
- **streams**: H.264 video and AAC audio, their durations within :data:`SYNC_TOLERANCE_MS`, the
  container within ``MAX_RENDER_DURATION_MS``;
- **black**: no black span (``blackdetect``) and a full decode without errors.

Exits non-zero if any check fails; with ``--frames`` the sampled frames are written as PNGs.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from edutoon.core.config import get_settings
from edutoon.providers.renderer import branding
from edutoon.providers.renderer.compositor import background

LOGO_TOLERANCE = 12.0
FOOTER_TOLERANCE = 12.0
SYNC_TOLERANCE_MS = 100
SAMPLES = (0.05, 0.25, 0.5, 0.75, 0.95)


def _probe(path: Path) -> dict:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,codec_name,width,height,duration,r_frame_rate",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return json.loads(out)


def _frame(path: Path, seconds: float, width: int, height: int) -> np.ndarray:
    raw = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-ss",
            f"{seconds:.3f}",
            "-i",
            str(path),
            "-frames:v",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-",
        ],
        capture_output=True,
        check=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape(height, width, 3).astype(np.int16)


def _logo_difference(frame: np.ndarray, width: int, height: int) -> float:
    plate = branding.logo_plate(width, height)
    x, y = branding.logo_position(width, height)
    base = background(width, height).convert("RGBA")
    expected_full = base.copy()
    expected_full.paste(plate, (x, y), plate)
    expected = np.asarray(expected_full.convert("RGB"), dtype=np.int16)
    region = (slice(y, y + plate.height), slice(x, x + plate.width))
    return float(np.abs(frame[region] - expected[region]).mean())


def _footer_difference(frame: np.ndarray, width: int, height: int) -> float:
    band = branding.footer_height(width, height)
    expected = np.asarray(background(width, height).convert("RGB"), dtype=np.int16)
    # The lowest 60% of the band: always footer, whatever a scene draws just above it.
    top = height - round(band * 0.6)
    return float(np.abs(frame[top:] - expected[top:]).mean())


def check(path: Path, frames_dir: Path | None) -> list[str]:
    problems: list[str] = []
    probe = _probe(path)
    video = next(s for s in probe["streams"] if s["codec_type"] == "video")
    audio = next((s for s in probe["streams"] if s["codec_type"] == "audio"), None)
    width, height = int(video["width"]), int(video["height"])
    total_s = float(probe["format"]["duration"])
    print(
        f"== {path.name}: {width}x{height} {video['codec_name']} {video['r_frame_rate']}, "
        f"{total_s:.2f} s"
    )
    if video["codec_name"] != "h264":
        problems.append("video is not H.264")
    if audio is None or audio["codec_name"] != "aac":
        problems.append("audio is missing or not AAC")
    else:
        drift_ms = abs(float(video["duration"]) - float(audio["duration"])) * 1000
        print(
            f"   streams: video {float(video['duration']):.3f} s, audio "
            f"{float(audio['duration']):.3f} s, difference {drift_ms:.0f} ms"
        )
        if drift_ms > SYNC_TOLERANCE_MS:
            problems.append(f"audio and video differ by {drift_ms:.0f} ms")
    if total_s * 1000 > get_settings().MAX_RENDER_DURATION_MS:
        problems.append("longer than the maximum render duration")
    for share in SAMPLES:
        at = total_s * share
        frame = _frame(path, at, width, height)
        logo = _logo_difference(frame, width, height)
        footer = _footer_difference(frame, width, height)
        ok = logo < LOGO_TOLERANCE and footer < FOOTER_TOLERANCE
        print(
            f"   t={at:7.2f} s  logo diff {logo:5.2f}  footer diff {footer:5.2f}  "
            f"{'ok' if ok else 'FAIL'}"
        )
        if not ok:
            problems.append(
                f"branding differs at {at:.2f} s (logo {logo:.1f}, footer {footer:.1f})"
            )
        if frames_dir is not None:
            frames_dir.mkdir(parents=True, exist_ok=True)
            Image.fromarray(frame.astype(np.uint8)).save(
                frames_dir / f"{path.stem}-{round(share * 100):02d}.png"
            )
    black = subprocess.run(
        [
            "ffmpeg",
            "-v",
            "info",
            "-i",
            str(path),
            "-vf",
            "blackdetect=d=0.5:pic_th=0.98",
            "-an",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    ).stderr
    spans = black.count("black_start")
    decode = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "null", "-"],
        capture_output=True,
        text=True,
    ).stderr.strip()
    print(f"   black spans: {spans}; decode errors: {'none' if not decode else decode[:120]}")
    if spans:
        problems.append(f"{spans} black span(s)")
    if decode:
        problems.append("decode errors")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("videos", nargs="+", type=Path)
    parser.add_argument("--frames", type=Path)
    args = parser.parse_args()
    failed = 0
    for path in args.videos:
        problems = check(path, args.frames)
        for problem in problems:
            print(f"   PROBLEM: {problem}")
        failed += bool(problems)
    print(f"\n{len(args.videos) - failed} of {len(args.videos)} videos pass")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
