"""Reading a narration WAV for the presenter's mouth (``domain.mouth_track`` does the judging).

The narration is 16-bit PCM written by the speech engine; this reads one file's samples (mixing a
stereo file down to its first channel is never needed - narration is mono) and returns the mouth
shapes. A file that cannot be read as 16-bit PCM is an error, not a silent closed mouth: a video
must not quietly lose the animation it was asked for.
"""

from __future__ import annotations

import array
import sys
import wave
from collections import OrderedDict
from pathlib import Path
from typing import Final

from edutoon.domain import mouth_track
from edutoon.providers.renderer.base import RendererError

_CACHE_LIMIT: Final = 64
_cache: OrderedDict[tuple[str, int, int], tuple[int, ...]] = OrderedDict()


def shapes_for_wav(path: Path) -> tuple[int, ...]:
    """The mouth shapes of the narration in ``path`` (one per ``mouth_track.STEP_MS``), cached by
    file identity - several scenes of one segment read the same file."""
    stat = path.stat()
    key = (str(path), stat.st_size, stat.st_mtime_ns)
    cached = _cache.get(key)
    if cached is not None:
        _cache.move_to_end(key)
        return cached
    try:
        with wave.open(str(path), "rb") as reader:
            if reader.getsampwidth() != 2 or reader.getcomptype() != "NONE":
                raise RendererError("A narration file could not be read for the presenter.")
            channels = reader.getnchannels()
            rate = reader.getframerate()
            raw = reader.readframes(reader.getnframes())
    except (wave.Error, EOFError, OSError) as exc:
        raise RendererError("A narration file could not be read for the presenter.") from exc
    samples = array.array("h")
    samples.frombytes(raw[: len(raw) - len(raw) % 2])
    if sys.byteorder == "big":
        samples.byteswap()
    shapes = mouth_track.segment_shapes(samples[::channels] if channels > 1 else samples, rate)
    _cache[key] = shapes
    while len(_cache) > _CACHE_LIMIT:
        _cache.popitem(last=False)
    return shapes
