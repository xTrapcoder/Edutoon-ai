"""The presenter's mouth timed to the narration (``domain.mouth_track``): speech-timed, not
phoneme lip-sync - pure, deterministic, scale-free and never moved by silence or noise."""

from __future__ import annotations

import math

import pytest

from edutoon.domain import mouth_track as m

RATE = 22_050


def _tone(ms: int, amplitude: int) -> list[int]:
    count = RATE * ms // 1000
    return [round(amplitude * math.sin(2 * math.pi * 180 * i / RATE)) for i in range(count)]


def _speechlike(amplitude: int) -> list[int]:
    """Four syllables: 240 ms of voice, 160 ms of pause, repeated."""
    out: list[int] = []
    for _ in range(4):
        out += _tone(240, amplitude) + [0] * (RATE * 160 // 1000)
    return out


def test_silence_and_room_noise_never_move_the_mouth() -> None:
    assert set(m.segment_shapes([0] * RATE, RATE)) == {0}
    assert set(m.segment_shapes(_tone(1_000, m.SILENCE_FLOOR - 60), RATE)) == {0}
    assert m.segment_shapes([], RATE) == ()


def test_voice_opens_the_mouth_and_a_pause_closes_it() -> None:
    shapes = m.segment_shapes(_speechlike(9_000), RATE)
    assert max(shapes) == 3 and min(shapes) == 0
    first_voice = shapes[:6]  # the first 240 ms
    assert first_voice[2] == 3 and first_voice[3] == 3
    pause = shapes[8:10]  # 320-400 ms of the first pause, after the decay
    assert 0 in pause


def test_a_quiet_voice_moves_the_mouth_as_much_as_a_loud_one() -> None:
    assert m.segment_shapes(_speechlike(1_500), RATE) == m.segment_shapes(_speechlike(15_000), RATE)


def test_the_mouth_never_closes_faster_than_one_shape_per_window() -> None:
    shapes = m.segment_shapes(_speechlike(9_000), RATE)
    assert all(a - b <= 1 for a, b in zip(shapes, shapes[1:], strict=False))


def test_it_is_deterministic() -> None:
    samples = _speechlike(7_000)
    assert m.segment_shapes(samples, RATE) == m.segment_shapes(list(samples), RATE)


def test_window_levels_count_whole_windows_and_judge_a_partial_one_on_its_samples() -> None:
    assert len(m.window_levels([100] * (RATE // 1000 * 400), RATE)) == 10
    levels = m.window_levels([5_000] * (RATE * 40 // 1000 + 10), RATE)
    assert len(levels) == 2 and levels[1] == 5_000
    with pytest.raises(ValueError):
        m.window_levels([1], 0)


def test_shape_at_is_closed_outside_the_track() -> None:
    track = (1, 2, 3)
    assert [m.shape_at(track, t) for t in (-1, 0, 39, 40, 119, 120, 5_000)] == [0, 1, 1, 2, 3, 0, 0]


def test_a_chunk_reads_the_segment_at_its_offset() -> None:
    track = tuple([0, 1, 2, 3] * 10)  # 1.6 s
    inside = m.chunk_shapes([m.MouthClip(track, 0)], 400)
    assert inside == tuple([0, 1, 2, 3] * 2 + [0, 1])
    # A segment that began 200 ms before the chunk: the chunk starts five windows in.
    shifted = m.chunk_shapes([m.MouthClip(track, -200)], 400)
    assert shifted == tuple(track[5:15])
    # A segment that starts 80 ms into the chunk: closed until it does.
    late = m.chunk_shapes([m.MouthClip(track, 80)], 400)
    assert late[:2] == (0, 0) and late[2:4] == (0, 1)


def test_a_chunk_with_no_narration_has_a_closed_mouth_and_no_duration_has_no_shapes() -> None:
    assert m.chunk_shapes([], 200) == (0, 0, 0, 0, 0)
    assert m.chunk_shapes([m.MouthClip((3, 3), 0)], 0) == ()
    assert len(m.chunk_shapes([m.MouthClip((3,), 0)], 41)) == 2  # a started window counts
