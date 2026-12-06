"""Measure how the narration voice actually paces a passage (needs the Piper voice files).

    uv run python scripts/measure_narration_pace.py
    PIPER_LENGTH_SCALE=1.1 PIPER_SENTENCE_PAUSE_MS=350 uv run python \
        scripts/measure_narration_pace.py

Synthesises a fixed, representative passage with the configured voice and speaking style, then
reads the WAV back and reports: total length, words per minute (spoken words over the whole
duration, so pauses count), and every silent gap of at least 80 ms between sentences - so "it
pauses naturally" or "it is too fast" is a measurement, not an impression. Writes the WAV to
``var/samples/`` so a person can listen to exactly what was measured. Read-only otherwise.
"""

from __future__ import annotations

import asyncio
import os
import wave
from pathlib import Path

import numpy as np

from edutoon.core.config import get_settings
from edutoon.providers import tts

PASSAGE = (
    "A portfolio manager is a person who manages money for clients. "
    "The agreement between the portfolio manager and the client defines the investment "
    "objectives, the services, and the rights and obligations of both sides. "
    "Portfolio managers must report suspicious transactions to the Financial Intelligence Unit "
    "within seven working days. "
    "A hurdle rate is the minimum return a fund must earn before a performance fee can be charged."
)

SILENCE_RMS = 200  # int16 amplitude: below this a 10 ms frame counts as silent
MIN_GAP_MS = 80


def silent_gaps(samples: np.ndarray, sample_rate: int) -> list[int]:
    frame = max(1, sample_rate // 100)  # 10 ms
    usable = len(samples) // frame * frame
    rms = np.sqrt(np.mean(samples[:usable].reshape(-1, frame).astype(np.float64) ** 2, axis=1))
    silent = rms < SILENCE_RMS
    gaps: list[int] = []
    run = 0
    started = False
    for is_silent in silent:
        if not is_silent:
            if started and run * 10 >= MIN_GAP_MS:
                gaps.append(run * 10)
            started = True
            run = 0
        else:
            run += 1
    return gaps


async def main() -> None:
    settings = get_settings()
    out_dir = Path("var/samples")
    out_dir.mkdir(parents=True, exist_ok=True)
    label = (
        f"len{settings.PIPER_LENGTH_SCALE}-pause{settings.PIPER_SENTENCE_PAUSE_MS}"
        f"-end{settings.PIPER_SEGMENT_END_PAUSE_MS}"
    )
    wav_path = out_dir / f"pace-{label}.wav"
    result = await tts.synthesize_to_wav_file(
        voices_dir=Path(settings.PIPER_VOICES_DIR),
        voice_model=settings.PIPER_VOICE_EN_GB,
        chunks=(PASSAGE,),
        wav_path=wav_path,
    )
    with wave.open(str(wav_path), "rb") as wav_file:
        samples = np.frombuffer(wav_file.readframes(wav_file.getnframes()), dtype=np.int16)
    words = len(PASSAGE.split())
    gaps = silent_gaps(samples, result.sample_rate)
    print(f"style: {label}  engine: {tts.engine_version()}")
    print(
        f"duration {result.duration_ms / 1000:.2f} s, {words} words, "
        f"{words / (result.duration_ms / 60_000):.0f} words per minute"
    )
    print(f"silent gaps >= {MIN_GAP_MS} ms: {gaps}")
    print(f"wav: {wav_path} ({os.path.getsize(wav_path)} bytes)")


if __name__ == "__main__":
    asyncio.run(main())
