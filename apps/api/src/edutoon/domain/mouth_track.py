"""The presenter's mouth, timed to the narration - pure domain logic (rule 1: no I/O).

A short-time loudness envelope of a segment's narration is turned into one of four mouth shapes per
:data:`STEP_MS` window: ``0`` closed, ``1`` slightly open, ``2`` open, ``3`` wide. It is
**speech-timed mouth movement, not phoneme lip-sync**: the mouth opens when the voice is loud and
closes in pauses, and it does not form the vowels or consonants being said. Nothing here claims
more, and the drawing is labelled the same way.

Integer arithmetic only (``math.isqrt``), so the same samples always give the same shapes on every
machine - a chunk's frames can then depend on the narration's own fingerprint
(``script_segment_audio.content_hash``) alone. Levels are judged against the segment's own loud
speech (its 90th-percentile window), so a quietly narrated segment moves as much as a loud one; a
window below :data:`SILENCE_FLOOR` is always closed, so room noise never moves the mouth.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import isqrt
from typing import Final

STEP_MS: Final = 40
"""One mouth shape is held for this long. Shorter than a syllable, longer than a video frame at
30 fps, so the mouth neither blurs nor flickers."""

SHAPES: Final = 4
"""Closed, slightly open, open, wide."""

SILENCE_FLOOR: Final = 250
"""A window whose RMS level (16-bit samples, so out of 32,768) is below this is silence: about
-42 dBFS, under the noise of any voice recording that is not silent."""

# Share of the segment's own loud level (percent) a window must reach for each further shape.
_SMALL_FROM_PERCENT: Final = 14
_OPEN_FROM_PERCENT: Final = 38
_WIDE_FROM_PERCENT: Final = 68
_REFERENCE_PERCENTILE: Final = 90


@dataclass(frozen=True, slots=True)
class MouthClip:
    """One segment's mouth shapes and where they sit relative to a chunk's start.

    ``offset_ms`` is the segment's start on the timeline minus the chunk's start: negative when the
    segment began before the chunk did.
    """

    shapes: tuple[int, ...]
    offset_ms: int


def window_levels(samples: Sequence[int], sample_rate: int, step_ms: int = STEP_MS) -> list[int]:
    """The RMS level of each ``step_ms`` window of ``samples`` (signed 16-bit values), as integers.
    A final partial window is judged on the samples it has."""
    if sample_rate <= 0 or step_ms <= 0:
        raise ValueError("The sample rate and the step must be positive.")
    size = max(1, sample_rate * step_ms // 1000)
    levels: list[int] = []
    for start in range(0, len(samples), size):
        window = samples[start : start + size]
        total = 0
        for value in window:
            total += int(value) * int(value)
        levels.append(isqrt(total // len(window)))
    return levels


def shapes_from_levels(levels: Sequence[int]) -> tuple[int, ...]:
    """Mouth shapes from window levels: judged against the segment's own loud speech, silence
    closed, and a mouth never closes faster than one shape per window (an open mouth does not snap
    shut between two syllables)."""
    if not levels:
        return ()
    ordered = sorted(levels)
    reference = ordered[min(len(ordered) - 1, len(ordered) * _REFERENCE_PERCENTILE // 100)]
    if reference < SILENCE_FLOOR:
        return (0,) * len(levels)
    small = max(SILENCE_FLOOR, reference * _SMALL_FROM_PERCENT // 100)
    opened = max(small + 1, reference * _OPEN_FROM_PERCENT // 100)
    wide = max(opened + 1, reference * _WIDE_FROM_PERCENT // 100)
    shapes: list[int] = []
    previous = 0
    for level in levels:
        if level < small:
            raw = 0
        elif level < opened:
            raw = 1
        elif level < wide:
            raw = 2
        else:
            raw = 3
        current = max(raw, previous - 1)
        shapes.append(current)
        previous = current
    return tuple(shapes)


def segment_shapes(samples: Sequence[int], sample_rate: int) -> tuple[int, ...]:
    """The mouth shapes of one segment's narration, one per :data:`STEP_MS` from its start."""
    return shapes_from_levels(window_levels(samples, sample_rate))


def shape_at(shapes: Sequence[int], t_ms: float) -> int:
    """The shape ``t_ms`` into ``shapes``; closed outside them."""
    if t_ms < 0:
        return 0
    index = int(t_ms) // STEP_MS
    return shapes[index] if index < len(shapes) else 0


def chunk_shapes(clips: Sequence[MouthClip], duration_ms: int) -> tuple[int, ...]:
    """The mouth shapes of one chunk, one per :data:`STEP_MS` from the chunk's start: for each
    window, the shape of the first clip whose narration covers it, else closed."""
    if duration_ms <= 0:
        return ()
    windows = -(-duration_ms // STEP_MS)
    result: list[int] = []
    for window in range(windows):
        t_ms = window * STEP_MS
        shape = 0
        for clip in clips:
            local = t_ms - clip.offset_ms
            if 0 <= local < len(clip.shapes) * STEP_MS:
                shape = clip.shapes[local // STEP_MS]
                break
        result.append(shape)
    return tuple(result)
