"""Narration pace and pauses (``providers.tts``; settings ``PIPER_LENGTH_SCALE``,
``PIPER_SENTENCE_PAUSE_MS``, ``PIPER_SEGMENT_END_PAUSE_MS``, ``SCRIPT_WORDS_PER_MINUTE``).

Added 2026-10-28 after the pace change (about 160 to 138 words a minute, with silence between
sentences and after each passage) shipped without a test of its own. Two kinds of test:

- the pause assembly itself, exactly, with a stand-in voice that yields fixed audio pieces (the
  arithmetic is the point - real Piper's durations vary slightly from run to run);
- real Piper (never mocked in this project): the silences are really in the file, and the script's
  words-per-minute estimate still matches what the voice actually takes to say a passage.
"""

from __future__ import annotations

import wave
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from edutoon.core.config import get_settings
from edutoon.providers import tts

VOICES_DIR = Path(__file__).resolve().parents[1] / "var" / "piper-voices"
VOICE_ID = "en_GB-cori-medium"
real_voice = pytest.mark.skipif(
    not (VOICES_DIR / f"{VOICE_ID}.onnx").exists(),
    reason=f"Piper voice {VOICE_ID} not downloaded - run `make voices` first",
)

RATE = 22_050


@dataclass
class _Piece:
    audio_int16_bytes: bytes
    sample_rate: int = RATE
    sample_width: int = 2
    sample_channels: int = 1


class _FixedVoice:
    """Yields one 100 ms piece of non-silent audio per sentence ("." ends one)."""

    def synthesize(self, text: str, syn_config: object = None) -> Iterator[_Piece]:
        for sentence in [s for s in text.split(".") if s.strip()]:
            del sentence
            yield _Piece(b"\x10\x00" * (RATE // 10))


def _frames(path: Path) -> int:
    with wave.open(str(path), "rb") as wav_file:
        return wav_file.getnframes()


def _silent_runs_ms(path: Path, *, min_ms: int) -> list[int]:
    """Every run of exactly-zero samples at least ``min_ms`` long, in ms."""
    with wave.open(str(path), "rb") as wav_file:
        rate = wav_file.getframerate()
        raw = wav_file.readframes(wav_file.getnframes())
    samples = [int.from_bytes(raw[i : i + 2], "little", signed=True) for i in range(0, len(raw), 2)]
    runs: list[int] = []
    run = 0
    for sample in [*samples, 1]:
        if sample == 0:
            run += 1
            continue
        if run * 1000 >= min_ms * rate:
            runs.append(round(run * 1000 / rate))
        run = 0
    return runs


def test_a_pause_goes_between_sentences_and_after_the_last_exactly(tmp_path: Path) -> None:
    plain, paused = tmp_path / "plain.wav", tmp_path / "paused.wav"
    chunks = ("One. Two. Three.", "Four.")  # a chunk boundary is a sentence boundary

    tts._synthesize_chunks_sync(_FixedVoice(), chunks, plain)  # type: ignore[arg-type]
    tts._synthesize_chunks_sync(
        _FixedVoice(),  # type: ignore[arg-type]
        chunks,
        paused,
        sentence_pause_ms=400,
        end_pause_ms=600,
    )

    speech = 4 * (RATE // 10)
    assert _frames(plain) == speech
    # three gaps between four sentences, then one passage-end pause
    assert _frames(paused) == speech + 3 * round(RATE * 0.4) + round(RATE * 0.6)
    assert _silent_runs_ms(paused, min_ms=300) == [400, 400, 400, 600]


def test_no_pause_settings_leave_the_audio_exactly_as_the_voice_made_it(tmp_path: Path) -> None:
    path = tmp_path / "out.wav"
    tts._synthesize_chunks_sync(_FixedVoice(), ("One. Two.",), path)  # type: ignore[arg-type]
    assert _silent_runs_ms(path, min_ms=1) == []


def test_the_pauses_are_part_of_the_engine_version_so_old_audio_is_redone(monkeypatch) -> None:
    get_settings.cache_clear()
    try:
        monkeypatch.setenv("PIPER_SENTENCE_PAUSE_MS", "400")
        monkeypatch.setenv("PIPER_SEGMENT_END_PAUSE_MS", "600")
        get_settings.cache_clear()
        with_pauses = tts.engine_version()
        monkeypatch.setenv("PIPER_SENTENCE_PAUSE_MS", "250")
        get_settings.cache_clear()
        other = tts.engine_version()
    finally:
        get_settings.cache_clear()
    assert "+pause400+end600" in with_pauses
    assert with_pauses != other


def test_the_default_pace_is_the_measured_one() -> None:
    settings = get_settings()
    assert settings.PIPER_LENGTH_SCALE == 1.15
    assert settings.PIPER_SENTENCE_PAUSE_MS == 400
    assert settings.PIPER_SEGMENT_END_PAUSE_MS == 600
    assert settings.SCRIPT_WORDS_PER_MINUTE == 135


TEACHING_PASSAGE = (
    "Photosynthesis is the process plants use to make their own food. "
    "They take in carbon dioxide from the air and water from the soil. "
    "Using the energy of sunlight, they turn these into glucose and oxygen. "
    "The oxygen is released into the air, and the glucose gives the plant energy to grow."
)


@real_voice
async def test_real_narration_has_the_pauses_between_its_sentences(tmp_path: Path) -> None:
    get_settings.cache_clear()
    path = tmp_path / "real.wav"
    await tts.synthesize_to_wav_file(
        voices_dir=VOICES_DIR, voice_model=VOICE_ID, chunks=(TEACHING_PASSAGE,), wav_path=path
    )
    runs = _silent_runs_ms(path, min_ms=390)
    # four sentences: three inserted pauses of at least 400 ms, then the 600 ms passage end
    assert len([run for run in runs if run >= 400]) >= 4
    assert runs[-1] >= 600


@real_voice
async def test_the_script_estimate_matches_what_the_voice_takes_to_say_it(tmp_path: Path) -> None:
    """The writer's length budget and every duration shown before narration come from
    ``SCRIPT_WORDS_PER_MINUTE``; if the voice's pace or pauses change without it, every target is
    missed. Measured on 2026-10-28: estimates within 1-3% of real narration."""
    get_settings.cache_clear()
    settings = get_settings()
    path = tmp_path / "pace.wav"
    result = await tts.synthesize_to_wav_file(
        voices_dir=VOICES_DIR, voice_model=VOICE_ID, chunks=(TEACHING_PASSAGE,), wav_path=path
    )
    words = len(TEACHING_PASSAGE.split())
    estimate_ms = round(words / settings.SCRIPT_WORDS_PER_MINUTE * 60_000)
    assert result.duration_ms == round(_frames(path) / result.sample_rate * 1000)
    assert abs(result.duration_ms - estimate_ms) / estimate_ms <= 0.15, (
        result.duration_ms,
        estimate_ms,
    )
