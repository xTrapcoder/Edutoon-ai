"""Render a short sample with the presenter's mouth following real narration - DEVELOPMENT ONLY.

    uv run python scripts/preview_presenter_speech.py [narration.wav]

Takes the first seconds of a narration WAV (default: the Piper review sample in ``var/samples``),
renders three scenes through the real ``PillowFfmpegRenderer`` (landscape, high quality, presenter
on, mouth timed to the voice), assembles them with that narration into
``var/samples/presenter/presenter-speech-sample.mp4`` and writes a contact sheet of the face
(``presenter-speech-faces.png``), one frame per 80 ms. The mouth is speech-timed, not phoneme
lip-sync; the sample shows what that looks like and nothing more.
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image

from edutoon.domain import mouth_track
from edutoon.domain import render as render_domain
from edutoon.providers.renderer import presenter as presenter_drawing
from edutoon.providers.renderer.base import (
    AssemblySpec,
    ChunkFile,
    ChunkSpec,
    NarrationPlacement,
    SpeechClip,
)
from edutoon.providers.renderer.engine import PillowFfmpegRenderer
from tests.render_helpers import scene_content

QUALITY = "high"
SAMPLE = Path("var/samples/review-30s-heart-lesson-len1.15-pause400-end600.wav")
OUT = Path("var/samples/presenter").resolve()
SCENE_MS = 3_000
TEMPLATES = ("title_card", "bullet_points", "split_text_illustration")


def _trim(source: Path, dest: Path, ms: int) -> int:
    with wave.open(str(source), "rb") as reader:
        rate = reader.getframerate()
        frames = reader.readframes(min(reader.getnframes(), rate * ms // 1000))
        params = reader.getparams()
    with wave.open(str(dest), "wb") as writer:
        writer.setparams(params)
        writer.writeframes(frames)
    return len(frames) // (params.sampwidth * params.nchannels) * 1000 // rate


async def main(source: Path) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    narration = OUT / "presenter-speech-narration.wav"
    narration_ms = _trim(source, narration, SCENE_MS * len(TEMPLATES))
    scenes = max(1, narration_ms // SCENE_MS)
    width, height = render_domain.output_size("horizontal", QUALITY)
    renderer = PillowFfmpegRenderer()
    chunks: list[ChunkFile] = []
    for index, template in enumerate(TEMPLATES[:scenes]):
        duration = SCENE_MS if index < scenes - 1 else narration_ms - SCENE_MS * index
        spec = ChunkSpec(
            template=template,
            content=scene_content(template, "How the heart pumps blood"),
            orientation="horizontal",
            width=width,
            height=height,
            fps=render_domain.FPS,
            duration_ms=duration,
            canonical_frames=render_domain.canonical_frames(duration),
            encoder="libx264",
            profile=render_domain.profile_for(QUALITY),
            presenter=render_domain.PRESENTER_DRAWING,
            speech=(SpeechClip(narration, -SCENE_MS * index),),
        )
        rendered = await renderer.render_chunk(spec, OUT / f"speech-chunk-{index}.mp4")
        chunks.append(ChunkFile(rendered.path, rendered.frame_count, spec.canonical_frames))
    video = OUT / "presenter-speech-sample.mp4"
    await renderer.assemble(
        AssemblySpec(
            chunks=chunks,
            narration=[NarrationPlacement(narration, 0, narration_ms)],
            fps=render_domain.FPS,
            encoder="libx264",
            profile=render_domain.profile_for(QUALITY),
            total_ms=narration_ms,
        ),
        video,
    )
    # The face, every 80 ms for the first 4.8 s, as one sheet.
    fx, fy = presenter_drawing.position(width, height)
    fw, fh = presenter_drawing.figure_size(width, height)
    tiles = []
    for i in range(60):
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", f"{i * 0.08:.3f}", "-i", str(video)]
            + ["-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            capture_output=True,
            check=True,
        ).stdout
        frame = np.frombuffer(raw, dtype=np.uint8).reshape(height, width, 3)
        tiles.append(frame[fy : fy + fh // 3, fx : fx + fw])
    columns = 10
    rows = [np.hstack(tiles[r * columns : (r + 1) * columns]) for r in range(len(tiles) // columns)]
    Image.fromarray(np.vstack(rows)).save(OUT / "presenter-speech-faces.png")
    with wave.open(str(narration), "rb") as reader:
        samples = np.frombuffer(reader.readframes(reader.getnframes()), dtype=np.int16)
    shapes = mouth_track.segment_shapes(samples.tolist(), 22_050)
    print("shapes (first 120 windows):", "".join(str(s) for s in shapes[:120]))
    print("video:", video, "faces:", OUT / "presenter-speech-faces.png")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(Path(sys.argv[1]) if len(sys.argv) > 1 else SAMPLE)))
