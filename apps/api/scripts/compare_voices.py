"""DEVELOPMENT ONLY - narrate the same passages with two Piper voices for an A/B listening test.

Each passage set is read out by every voice with the production narration settings (length scale,
pauses: ``providers.tts``), written to ``--out`` as ``{set}-{voice}.wav``, read back from the file's
own header, and checked: sample rate, duration, peak, clipped samples and the share of silence. The
results are printed and written to ``report.json``. Nothing touches the database.

    uv run python scripts/compare_voices.py --out var/samples/voice-ab-2026-10-30
"""

from __future__ import annotations

import argparse
import array
import asyncio
import json
import sys
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from edutoon.core.config import get_settings  # noqa: E402
from edutoon.providers.tts import engine_version, synthesize_to_wav_file  # noqa: E402

# The first 33 s of the 2026-10-28 heart lesson (script 01a18228-...-8f4e69b051b3), passage by
# passage, exactly as narrated then (tests/data/measured_narration_2026-10-30.json).
HEART = (
    "The human heart is about the size of a fist.",
    "It has four chambers: two atria and two ventricles.",
    "The heart has two main sides: the right and the left. The right side receives deoxygenated "
    "blood, while the left side receives oxygenated blood.",
    "The left ventricle has a thicker wall than the right ventricle. The thicker wall of the left "
    "ventricle allows it to generate more force to pump blood throughout the body.",
    "Today, we will learn about the valves and heartbeat in the human heart.",
)

# Abbreviations, figures and product names from the real Law Buddy and finance scripts.
TECHNICAL = (
    "AI techniques such as ML, Deep Learning, NLP, and RL are used to understand legal questions.",
    "Supabase is used for secure user authentication, database management, and real-time "
    "synchronization.",
    "OCR functionality integrates Tesseract.js for text extraction from legal documents.",
    "The 50/30/20 guideline suggests 50% for needs, 30% for wants and 20% for savings.",
    "A SIP of 5,000 rupees a month for 10 years, at 12% a year, grows to about 11.6 lakh rupees.",
)

SETS = {"heart": HEART, "technical": TECHNICAL}


def _inspect(path: Path) -> dict[str, object]:
    with wave.open(str(path), "rb") as wav:
        rate, width, channels, frames = (
            wav.getframerate(),
            wav.getsampwidth(),
            wav.getnchannels(),
            wav.getnframes(),
        )
        raw = wav.readframes(frames)
    samples = array.array("h", raw)
    peak = max((abs(s) for s in samples), default=0)
    clipped = sum(1 for s in samples if abs(s) >= 32_767)
    quiet = sum(1 for s in samples if abs(s) < 300)
    return {
        "sample_rate": rate,
        "sample_width_bytes": width,
        "channels": channels,
        "duration_ms": round(frames / rate * 1000),
        "peak": peak,
        "clipped_samples": clipped,
        "quiet_share": round(quiet / len(samples), 3) if samples else None,
    }


async def _main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument(
        "--voices", nargs="+", default=["en_GB-cori-medium", "en_IN-navgurukul_spicor-medium"]
    )
    args = parser.parse_args()
    settings = get_settings()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report: dict[str, object] = {
        "engine": engine_version(),
        "length_scale": settings.PIPER_LENGTH_SCALE,
        "sentence_pause_ms": settings.PIPER_SENTENCE_PAUSE_MS,
        "end_pause_ms": settings.PIPER_SEGMENT_END_PAUSE_MS,
        "samples": [],
    }
    for name, passages in SETS.items():
        words = sum(len(p.split()) for p in passages)
        for voice in args.voices:
            path = out / f"{name}-{voice}.wav"
            await synthesize_to_wav_file(
                voices_dir=Path(settings.PIPER_VOICES_DIR),
                voice_model=voice,
                chunks=passages,
                wav_path=path,
            )
            facts = _inspect(path)
            facts.update(
                set=name,
                voice=voice,
                path=str(path.resolve()),
                words=words,
                words_per_minute=round(words / (int(facts["duration_ms"]) / 60_000), 1),  # type: ignore[call-overload]
                text=" ".join(passages),
            )
            report["samples"].append(facts)  # type: ignore[attr-defined]
            print(json.dumps({k: v for k, v in facts.items() if k != "text"}))
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    asyncio.run(_main())
