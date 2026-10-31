"""The Indian-English voice option (2026-10-30): a known, pinned voice that is configurable but not
the default, labelled for what it is, never a silent fallback, and narrated with its own pace in
the 600 s estimate (``domain.tts_voice``, ``core.config``, ``domain.script_ceiling``).
"""

from __future__ import annotations

import hashlib
import json
import wave
from pathlib import Path

import pytest
from pydantic import ValidationError

from edutoon.core.config import Settings
from edutoon.domain.script_ceiling import pace_percent, spoken_ms_upper_bound
from edutoon.domain.tts_voice import (
    EN_IN_NAVGURUKUL_VOICE,
    KNOWN_VOICES,
    en_in_label_problem,
    narration_voice_problem,
    select_voice,
    voice_pace_percent,
)
from edutoon.providers import tts

VOICES_DIR = Path(__file__).resolve().parents[1] / "var" / "piper-voices"
EN_GB = "en_GB-cori-medium"


# --- the registry and the label -------------------------------------------------------------------


def test_the_indian_voice_is_recorded_with_its_accent_licence_and_exact_file():
    voice = KNOWN_VOICES[EN_IN_NAVGURUKUL_VOICE]
    assert voice.accent == "en-IN"
    assert voice.licence == "AGPL-3.0"
    assert voice.source_repository == "navgurukul-ai-labs/text-to-speech-en-IN-piper"
    assert len(voice.onnx_sha256) == 64 and voice.onnx_size == 63_516_050


def test_the_british_voice_is_never_presented_as_indian():
    assert EN_GB not in KNOWN_VOICES
    problem = en_in_label_problem(EN_GB, is_temporary_substitute=False)
    assert problem is not None and "stand-in" in problem
    assert en_in_label_problem(EN_GB, is_temporary_substitute=True) is None


def test_a_genuine_indian_voice_is_never_labelled_a_stand_in():
    assert en_in_label_problem(EN_IN_NAVGURUKUL_VOICE, is_temporary_substitute=False) is None
    assert en_in_label_problem(EN_IN_NAVGURUKUL_VOICE, is_temporary_substitute=True) is not None


def test_an_unknown_voice_cannot_be_declared_indian():
    assert en_in_label_problem("en_US-lessac-medium", is_temporary_substitute=False) is not None


# --- configuration --------------------------------------------------------------------------------


def test_the_default_en_in_voice_is_the_approved_indian_one(monkeypatch):
    """Approved by the owner after listening (2026-10-31); an en-IN project's default narrator is
    a genuine Indian-English voice, not labelled a stand-in."""
    monkeypatch.delenv("PIPER_VOICE_EN_IN", raising=False)
    monkeypatch.delenv("PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE", raising=False)
    defaults = Settings.model_fields
    assert defaults["PIPER_VOICE_EN_IN"].default == EN_IN_NAVGURUKUL_VOICE
    assert defaults["PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE"].default is False
    assert defaults["PIPER_VOICE_EN_GB"].default == EN_GB


def test_the_indian_voice_can_be_chosen_for_en_in_projects(monkeypatch):
    monkeypatch.setenv("PIPER_VOICE_EN_IN", EN_IN_NAVGURUKUL_VOICE)
    monkeypatch.setenv("PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE", "false")
    settings = Settings()
    chosen = select_voice(
        "en-IN",
        en_gb_voice_model=settings.PIPER_VOICE_EN_GB,
        en_in_voice_model=settings.PIPER_VOICE_EN_IN,
        en_in_is_temporary_substitute=settings.PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE,
    )
    assert (chosen.voice_model, chosen.is_temporary_substitute) == (EN_IN_NAVGURUKUL_VOICE, False)
    # en-GB projects keep the British voice.
    british = select_voice(
        "en-GB",
        en_gb_voice_model=settings.PIPER_VOICE_EN_GB,
        en_in_voice_model=settings.PIPER_VOICE_EN_IN,
        en_in_is_temporary_substitute=settings.PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE,
    )
    assert british.voice_model == EN_GB


@pytest.mark.parametrize(
    ("voice", "substitute"),
    [(EN_GB, "false"), (EN_IN_NAVGURUKUL_VOICE, "true"), ("en_US-lessac-medium", "false")],
)
def test_start_up_refuses_a_label_that_disagrees_with_the_voice(monkeypatch, voice, substitute):
    monkeypatch.setenv("PIPER_VOICE_EN_IN", voice)
    monkeypatch.setenv("PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE", substitute)
    with pytest.raises(ValidationError, match="PIPER_VOICE_EN_IN"):
        Settings()


# --- no silent fallback ---------------------------------------------------------------------------


def test_a_missing_indian_voice_fails_and_never_falls_back_to_the_british_one(tmp_path):
    (tmp_path / f"{EN_GB}.onnx").write_bytes(b"")  # the British voice is "there"
    with pytest.raises(FileNotFoundError, match=EN_IN_NAVGURUKUL_VOICE):
        tts.load_voice(tmp_path, EN_IN_NAVGURUKUL_VOICE)


# --- the 600 s estimate knows the narrating voice -------------------------------------------------

# What the Indian voice really took (2026-10-30, scripts/narrate_script_with_voice.py, production
# length scale and pauses) for five scripts of tests/data/measured_narration_2026-10-30.json.
EN_IN_MEASURED_MS = {
    "3ab455": 515_668,
    "1a1590": 687_826,
    "b051b3": 179_622,
    "774688": 126_125,
    "003862": 127_743,
}


def test_the_ceiling_estimate_covers_the_indian_voices_real_narration():
    data = json.loads(
        (Path(__file__).parent / "data" / "measured_narration_2026-10-30.json").read_text("utf-8")
    )
    pace = voice_pace_percent(EN_IN_NAVGURUKUL_VOICE)
    checked = 0
    for script in data["scripts"]:
        measured = EN_IN_MEASURED_MS.get(script["script"][-6:])
        if measured is None:
            continue
        texts = [text for _, _, text in script["passages"]]
        bound = sum(
            spoken_ms_upper_bound(
                text, sentence_pause_ms=400, end_pause_ms=600, voice_pace_percent=pace
            )
            for text in texts
        )
        unscaled = sum(
            spoken_ms_upper_bound(text, sentence_pause_ms=400, end_pause_ms=600) for text in texts
        )
        assert bound >= measured * 1.05, script["script"]
        assert unscaled < measured * 1.05  # the calibration voice's estimate alone is not enough
        checked += 1
    assert checked == len(EN_IN_MEASURED_MS)


def test_voice_pace_scales_the_estimate_and_the_selection_pace():
    assert voice_pace_percent(EN_GB) == 100
    assert voice_pace_percent(EN_IN_NAVGURUKUL_VOICE) == 111
    text = "The left ventricle has a thicker wall than the right ventricle."
    base = spoken_ms_upper_bound(text, sentence_pause_ms=400, end_pause_ms=600)
    slow = spoken_ms_upper_bound(
        text, sentence_pause_ms=400, end_pause_ms=600, voice_pace_percent=111
    )
    assert slow > base
    technical = ["OCR functionality integrates Tesseract.js for text extraction from documents."]
    assert pace_percent(technical, words_per_minute=135, voice_pace_percent=111) > pace_percent(
        technical, words_per_minute=135
    )
    with pytest.raises(ValueError):
        spoken_ms_upper_bound(text, sentence_pause_ms=0, end_pause_ms=0, voice_pace_percent=99)


# --- the installed voice really narrates ---------------------------------------------------------

_installed = (VOICES_DIR / f"{EN_IN_NAVGURUKUL_VOICE}.onnx").exists()


@pytest.mark.skipif(not _installed, reason="the Indian-English voice is not downloaded")
def test_the_installed_indian_voice_is_the_inspected_file():
    content = (VOICES_DIR / f"{EN_IN_NAVGURUKUL_VOICE}.onnx").read_bytes()
    assert hashlib.sha256(content).hexdigest() == KNOWN_VOICES[EN_IN_NAVGURUKUL_VOICE].onnx_sha256
    config = json.loads((VOICES_DIR / f"{EN_IN_NAVGURUKUL_VOICE}.onnx.json").read_text("utf-8"))
    assert config["audio"]["sample_rate"] == 22_050 and config["num_speakers"] == 1


@pytest.mark.skipif(not _installed, reason="the Indian-English voice is not downloaded")
async def test_the_indian_voice_narrates_a_real_passage(tmp_path):
    path = tmp_path / "en_in.wav"
    result = await tts.synthesize_to_wav_file(
        voices_dir=VOICES_DIR,
        voice_model=EN_IN_NAVGURUKUL_VOICE,
        chunks=("The human heart is about the size of a fist.", "It has four chambers."),
        wav_path=path,
    )
    with wave.open(str(path), "rb") as wav:
        assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (22_050, 1, 2)
        assert wav.getnframes() > 22_050 * 2  # more than two seconds of speech and pauses
    assert result.duration_ms > 2_000


# --- an English (India) project is never narrated by the British voice (2026-10-31) ---------------
# A reviewer found a video for an English (India) project narrated in British English: the default
# en-IN voice is the British stand-in, which was only labelled, not refused.


def _selection(language, voice, substitute):
    return select_voice(
        language,
        en_gb_voice_model=EN_GB,
        en_in_voice_model=voice,
        en_in_is_temporary_substitute=substitute,
    )


def test_an_en_in_project_is_refused_the_british_stand_in_with_a_clear_reason():
    problem = narration_voice_problem("en-IN", _selection("en-IN", EN_GB, True))
    assert problem is not None
    assert EN_GB in problem and "English (India)" in problem and "PIPER_VOICE_EN_IN" in problem
    assert "no other voice was substituted" in problem


def test_a_genuine_indian_voice_may_narrate_an_en_in_project():
    selection = _selection("en-IN", EN_IN_NAVGURUKUL_VOICE, False)
    assert narration_voice_problem("en-IN", selection) is None


def test_a_voice_that_is_not_known_to_be_indian_is_refused_even_if_labelled_genuine():
    # (start-up refuses this label too; the guard does not rely on that.)
    assert narration_voice_problem("en-IN", _selection("en-IN", "en_US-lessac-medium", False))


def test_en_gb_projects_keep_the_british_voice_without_complaint():
    assert narration_voice_problem("en-GB", _selection("en-GB", EN_GB, True)) is None
