"""Which Piper voice narrates which project language (Phase 8) - pure logic,
no I/O (rule 1).

Piper's catalogue has no genuine Indian-English voice (see
apps/api/README.md, "Text-to-speech" - the candidates investigated and why).
Rather than silently narrate an ``en-IN`` project with a generic or
mislabelled voice, :func:`select_voice` returns an explicit
``is_temporary_substitute`` flag whenever the caller says the configured
``en-IN`` voice is standing in for a language it does not genuinely speak -
``services.script_audio`` persists this flag on every audio row it writes,
and the API and frontend surface it, so an en-IN segment's audio is always
labelled for what it actually is, never presented as Indian English.

A genuine Indian-English (or other company/commercial) TTS provider replaces
this module's mapping later without changing anything downstream: every
caller already goes through :func:`select_voice`, never a hand-picked model
id.
"""

from __future__ import annotations

from dataclasses import dataclass

from edutoon.domain.generation_settings import LANGUAGE_EN_IN, Language


@dataclass(frozen=True, slots=True)
class VoiceSelection:
    voice_model: str
    is_temporary_substitute: bool


def select_voice(
    language: Language,
    *,
    en_gb_voice_model: str,
    en_in_voice_model: str,
    en_in_is_temporary_substitute: bool,
) -> VoiceSelection:
    """The voice to synthesise ``language`` with.

    ``en_in_is_temporary_substitute`` is read verbatim, never inferred by
    comparing the two model ids: whether the ``en-IN`` voice genuinely speaks
    Indian English is a fact about the configured model, stated explicitly by
    the caller (``core.config``), not guessed from whether it happens to
    match the ``en-GB`` one.
    """
    if language == LANGUAGE_EN_IN:
        return VoiceSelection(
            voice_model=en_in_voice_model,
            is_temporary_substitute=en_in_is_temporary_substitute,
        )
    return VoiceSelection(voice_model=en_gb_voice_model, is_temporary_substitute=False)


@dataclass(frozen=True, slots=True)
class KnownVoice:
    """A Piper voice this project has inspected: what accent it really speaks, under which licence,
    and exactly which file it is (so a download can be checked, never trusted)."""

    voice_id: str
    accent: Language
    licence: str
    source_repository: str
    source_onnx: str
    onnx_sha256: str
    onnx_size: int
    pace_percent: int
    """How long this voice takes to say a text, as a whole percentage of the time the production
    voice (``en_GB-cori-medium``, which ``domain.script_ceiling`` is calibrated on) takes, rounded
    up from the slowest script measured."""


EN_IN_NAVGURUKUL_VOICE = "en_IN-navgurukul_spicor-medium"

KNOWN_VOICES: dict[str, KnownVoice] = {
    EN_IN_NAVGURUKUL_VOICE: KnownVoice(
        # Inspected 2026-10-30: a Piper (1.3.0) voice fine-tuned from LJSpeech on an Indian-English
        # speech corpus ("spicor"), one speaker, 22,050 Hz, espeak "en-us" phonemes; public and
        # ungated on Hugging Face. AGPL-3.0: the owner decides whether that licence is acceptable
        # (docs/master-checklist.md) - until then it is an option, never the default.
        voice_id=EN_IN_NAVGURUKUL_VOICE,
        accent="en-IN",
        licence="AGPL-3.0",
        source_repository="navgurukul-ai-labs/text-to-speech-en-IN-piper",
        source_onnx="en_IN-dataset=spicor-english-base=ljspeech-epochs=1089.onnx",
        onnx_sha256="e19debae94b70ecc9d22603820373c4dc9bfceb4de8675e1138d2072fca11494",
        onnx_size=63_516_050,
        # Measured 2026-10-30 on five real scripts, with the production length scale and pauses:
        # 1.032-1.106 times the production voice's narration of the same passages (slower on plain
        # wording than on technical) - scripts/narrate_script_with_voice.py.
        pace_percent=111,
    ),
}
"""Voices whose accent has been inspected. ``en_GB-cori-medium`` (the ``rhasspy/piper-voices``
catalogue, British English) is not listed: it is never claimed to be anything but British."""


def narration_voice_problem(language: Language, selection: VoiceSelection) -> str | None:
    """Why ``selection`` may not narrate a ``language`` project, or ``None`` when it may.

    An ``en-IN`` project is narrated only by a voice that really speaks Indian English. A
    stand-in (the British voice, however it is labelled) is refused: the narration stops and says
    why, rather than quietly producing British English for a project that asks for Indian."""
    if language != LANGUAGE_EN_IN:
        return None
    known = KNOWN_VOICES.get(selection.voice_model)
    genuine = known is not None and known.accent == LANGUAGE_EN_IN
    if genuine and not selection.is_temporary_substitute:
        return None
    return (
        f"This project is set to English (India), but its configured narration voice "
        f"'{selection.voice_model}' is not an Indian-English voice. Narration was not started, "
        "and no other voice was substituted. Install an Indian-English voice and set "
        "PIPER_VOICE_EN_IN to it (see docs/indian-voice-approval-pack-2026-10-31.md), or change "
        "the project's language to English (UK)."
    )


def en_in_label_problem(en_in_voice_model: str, *, is_temporary_substitute: bool) -> str | None:
    """Why the configured ``en-IN`` voice and its label disagree, or ``None`` when they agree.

    A voice may be presented as genuine Indian English only if it is a :data:`KNOWN_VOICES` entry
    whose accent is ``en-IN``; and a voice that is one is never labelled a stand-in."""
    known = KNOWN_VOICES.get(en_in_voice_model)
    genuine = known is not None and known.accent == LANGUAGE_EN_IN
    if not is_temporary_substitute and not genuine:
        return (
            f"PIPER_VOICE_EN_IN '{en_in_voice_model}' is not a known Indian-English voice, so "
            "PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE must stay true (it is labelled a stand-in)."
        )
    if is_temporary_substitute and genuine:
        return (
            f"PIPER_VOICE_EN_IN '{en_in_voice_model}' is a genuine Indian-English voice; set "
            "PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE=false so it is not labelled a stand-in."
        )
    return None


def voice_pace_percent(voice_model: str) -> int:
    """How long ``voice_model`` takes to narrate, as a percentage of the calibration voice: its
    :data:`KNOWN_VOICES` figure, else 100 (the calibration voice itself)."""
    known = KNOWN_VOICES.get(voice_model)
    return 100 if known is None else known.pace_percent
