"""The presenter (``providers.renderer.presenter``, ``RENDER_PRESENTER_ENABLED``): opt-in, beside
the content and never over it, part of a chunk's fingerprint only when it is on."""

from __future__ import annotations

import math
import struct
import subprocess
import wave
from pathlib import Path

import numpy as np
import pytest

from edutoon.domain import render as render_domain
from edutoon.domain.storyboard_template import TEMPLATES
from edutoon.providers.renderer import (
    PillowFfmpegRenderer,
    RendererError,
    SpeechClip,
    branding,
    speech_levels,
)
from edutoon.providers.renderer import presenter as presenter_drawing
from edutoon.providers.renderer.base import ChunkSpec
from edutoon.providers.renderer.compositor import SceneCompositor, background
from tests.render_helpers import requires_ffmpeg, scene_content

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


# --- the mouth follows the narration (``domain.mouth_track``) ---------------------------------


def _mouth_compositor(mouth):
    return SceneCompositor(
        template="title_card",
        content=scene_content("title_card", "Taxation in PMS"),
        orientation="horizontal",
        width=W,
        height=H,
        duration_ms=3_000,
        presenter=render_domain.PRESENTER_DRAWING,
        mouth=mouth,
    )


def _figure_region(compositor, t_ms):
    frame = np.asarray(compositor.frame(t_ms).convert("RGB"), dtype=np.int16)
    x, y = presenter_drawing.position(W, H)
    fw, fh = presenter_drawing.figure_size(W, H)
    return frame[y : y + fh, x : x + fw]


def test_the_mouth_shape_is_part_of_the_frame_state_so_it_is_redrawn() -> None:
    compositor = _mouth_compositor((0, 1, 2, 3))
    assert [compositor.state_key(t)[-1] for t in (0, 40, 80, 120, 160)] == [0, 1, 2, 3, 0]
    assert compositor.frame(40).tobytes() != compositor.frame(120).tobytes()


def test_each_open_shape_is_drawn_differently_and_closed_is_the_smile() -> None:
    frames = {
        shape: _figure_region(_mouth_compositor((shape,)), 0).tobytes() for shape in (0, 1, 2, 3)
    }
    assert len(set(frames.values())) == 4
    no_narration = _figure_region(_mouth_compositor(None), 0).tobytes()
    assert no_narration == frames[0]  # no narration to follow: the closed smile


def test_a_chunk_without_narration_is_not_given_a_mouth_state() -> None:
    assert _mouth_compositor(None).state_key(0)[-1] is None


def test_the_mouth_changes_only_the_figure_never_the_content() -> None:
    closed = np.asarray(_mouth_compositor((0,)).frame(0).convert("RGB"), dtype=np.int16)
    wide = np.asarray(_mouth_compositor((3,)).frame(0).convert("RGB"), dtype=np.int16)
    changed = np.abs(closed - wide).sum(axis=2) > 0
    x, y = presenter_drawing.position(W, H)
    fw, fh = presenter_drawing.figure_size(W, H)
    inside = np.zeros_like(changed)
    inside[y : y + fh, x : x + fw] = True
    assert changed.any() and not (changed & ~inside).any()


def test_speech_is_part_of_a_presenter_chunks_fingerprint_only() -> None:
    common = dict(
        template="bullet_points",
        content=scene_content("bullet_points", "Tax"),
        duration_ms=3_000,
        orientation="horizontal",
        quality="high",
        encoder="libx264",
    )
    heard = (render_domain.SpeechSource("seg-0", "audio-a", -500, 6_000),)
    other = (render_domain.SpeechSource("seg-0", "audio-b", -500, 6_000),)
    moved = (render_domain.SpeechSource("seg-0", "audio-a", -900, 6_000),)
    presenter = render_domain.PRESENTER_DRAWING
    base = render_domain.chunk_fingerprint(**common, presenter=presenter)  # type: ignore[arg-type]
    with_speech = render_domain.chunk_fingerprint(
        **common,  # type: ignore[arg-type]
        presenter=presenter,
        speech=heard,
    )
    assert with_speech != base
    for changed in (other, moved):
        assert (
            render_domain.chunk_fingerprint(
                **common,  # type: ignore[arg-type]
                presenter=presenter,
                speech=changed,
            )
            != with_speech
        )
    # The segment's id is not an input: only what the audio is and where it sits.
    renamed = (render_domain.SpeechSource("seg-9", "audio-a", -500, 6_000),)
    assert (
        render_domain.chunk_fingerprint(
            **common,  # type: ignore[arg-type]
            presenter=presenter,
            speech=renamed,
        )
        == with_speech
    )
    # Without the presenter there is no mouth, so narration is not an input.
    assert render_domain.chunk_fingerprint(
        **common,  # type: ignore[arg-type]
        speech=heard,
    ) == render_domain.chunk_fingerprint(**common)  # type: ignore[arg-type]


def _segments():
    def scene(i, start, d):
        return render_domain.SceneInput(i, start, d, "title_card", {"title": f"S{i}"})

    return [
        render_domain.SegmentInput(
            "seg-0", 0, 4_000, "audio-0", [scene(0, 0, 1_500), scene(1, 1_500, 2_500)]
        ),
        render_domain.SegmentInput("seg-1", 1, 3_000, "audio-1", [scene(0, 4_000, 3_000)]),
    ]


def _plan(*, presenter: bool, orientation: str = "horizontal"):
    return render_domain.build_render_plan(
        _segments(),
        orientation=orientation,
        quality="high",
        encoder="libx264",
        presenter=presenter,
    )


def test_each_presenter_chunk_hears_exactly_the_narration_that_overlaps_it() -> None:
    chunks = _plan(presenter=True).chunks
    assert [[(x.segment_id, x.offset_ms) for x in c.speech] for c in chunks] == [
        [("seg-0", 0)],  # scene 0 starts the first segment
        [("seg-0", -1_500)],  # scene 1 begins 1.5 s into it
        [("seg-1", 0)],
    ]
    assert [x.duration_ms for c in chunks for x in c.speech] == [4_000, 4_000, 3_000]


def test_without_the_presenter_or_in_portrait_no_narration_is_heard_and_nothing_changes() -> None:
    off = _plan(presenter=False)
    assert all(c.speech == () and c.presenter is None for c in off.chunks)
    portrait = _plan(presenter=True, orientation="vertical")
    assert all(c.speech == () and c.presenter is None for c in portrait.chunks)
    plain = render_domain.build_render_plan(
        _segments(), orientation="horizontal", quality="high", encoder="libx264"
    )
    assert plain.chunk_hashes == off.chunk_hashes


def test_re_narrating_one_segment_re_renders_only_the_chunks_that_hear_it() -> None:
    before = _plan(presenter=True).chunks
    segments = _segments()
    segments[1] = render_domain.SegmentInput(
        "seg-1", 1, 3_000, "audio-1-new", list(segments[1].scenes)
    )
    after = render_domain.build_render_plan(
        segments, orientation="horizontal", quality="high", encoder="libx264", presenter=True
    ).chunks
    assert [a.chunk_hash == b.chunk_hash for a, b in zip(before, after, strict=True)] == [
        True,
        True,
        False,
    ]


# --- the narration file, and a chunk rendered with it ------------------------------------------


def _write_speechlike_wav(path: Path) -> None:
    """Voice from 0 to 240 ms, a pause to 400 ms, voice again to 640 ms (22.05 kHz mono)."""
    rate = 22_050

    def tone(ms: int) -> list[int]:
        return [
            round(9_000 * math.sin(2 * math.pi * 180 * i / rate)) for i in range(rate * ms // 1000)
        ]

    samples = tone(240) + [0] * (rate * 160 // 1000) + tone(240)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(struct.pack(f"<{len(samples)}h", *samples))


def test_a_narration_file_gives_the_shapes_of_its_voice_and_its_pauses(tmp_path: Path) -> None:
    path = tmp_path / "n.wav"
    _write_speechlike_wav(path)
    shapes = speech_levels.shapes_for_wav(path)
    assert len(shapes) == 16 and shapes[3] == 3 and 0 in shapes[8:10] and shapes[13] == 3
    assert speech_levels.shapes_for_wav(path) is shapes  # the same file is read once


def test_a_narration_file_that_cannot_be_read_fails_instead_of_a_silent_mouth(
    tmp_path: Path,
) -> None:
    broken = tmp_path / "n.wav"
    broken.write_bytes(b"not audio at all")
    with pytest.raises(RendererError) as caught:
        speech_levels.shapes_for_wav(broken)
    assert str(tmp_path) not in str(caught.value)
    eight_bit = tmp_path / "e.wav"
    with wave.open(str(eight_bit), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(1)
        wav.setframerate(22_050)
        wav.writeframes(bytes([128]) * 100)
    with pytest.raises(RendererError):
        speech_levels.shapes_for_wav(eight_bit)


def _chunk_spec(speech: tuple[SpeechClip, ...]) -> ChunkSpec:
    width, height = render_domain.output_size("horizontal", "low")
    return ChunkSpec(
        template="title_card",
        content=scene_content("title_card", "Taxation in PMS"),
        orientation="horizontal",
        width=width,
        height=height,
        fps=render_domain.FPS,
        duration_ms=640,
        canonical_frames=render_domain.canonical_frames(640),
        encoder="libx264",
        profile=render_domain.profile_for("low"),
        presenter=render_domain.PRESENTER_DRAWING,
        speech=speech,
    )


def _frame(path: Path, at_s: float, size: tuple[int, int]) -> np.ndarray:
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(at_s), "-i", str(path)]
        + ["-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True,
        check=True,
    ).stdout
    return np.frombuffer(raw, dtype=np.uint8).reshape(size[1], size[0], 3).astype(np.int16)


@requires_ffmpeg
async def test_a_rendered_chunk_has_a_mouth_that_opens_with_the_voice(tmp_path: Path) -> None:
    voiced_wav, silent_wav = tmp_path / "v.wav", tmp_path / "s.wav"
    _write_speechlike_wav(voiced_wav)
    with wave.open(str(silent_wav), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(22_050)
        wav.writeframes(bytes(2 * 22_050))
    renderer = PillowFfmpegRenderer()
    heard = await renderer.render_chunk(
        _chunk_spec((SpeechClip(voiced_wav, 0),)), tmp_path / "a.mp4"
    )
    quiet = await renderer.render_chunk(
        _chunk_spec((SpeechClip(silent_wav, 0),)), tmp_path / "q.mp4"
    )
    mute = await renderer.render_chunk(_chunk_spec(()), tmp_path / "b.mp4")
    assert heard.frame_count == mute.frame_count == render_domain.canonical_frames(640)
    size = render_domain.output_size("horizontal", "low")
    x, y = presenter_drawing.position(*size)
    fw, fh = presenter_drawing.figure_size(*size)
    face = (slice(y, y + fh // 3), slice(x, x + fw))
    # While the voice speaks the mouth is open; the same instant of a mute figure is the smile.
    assert np.abs(_frame(heard.path, 0.12, size)[face] - _frame(mute.path, 0.12, size)[face]).sum()
    # A narration with no sound draws the closed smile throughout: the very file a mute figure gets.
    assert quiet.path.read_bytes() == mute.path.read_bytes()


async def test_a_speech_clip_that_is_missing_fails_the_chunk_clearly(tmp_path: Path) -> None:
    renderer = PillowFfmpegRenderer()
    with pytest.raises((RendererError, FileNotFoundError)):
        await renderer.render_chunk(
            _chunk_spec((SpeechClip(tmp_path / "gone.wav", 0),)), tmp_path / "c.mp4"
        )
