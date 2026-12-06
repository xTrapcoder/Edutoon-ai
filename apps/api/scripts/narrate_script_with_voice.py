"""DEVELOPMENT ONLY - narrate a whole measured script with another voice, passage by passage.

Reads a script's passages from ``tests/data/measured_narration_2026-10-30.json`` (by the end of its
id), synthesises each with ``--voice`` exactly as production does (one WAV per passage, the
production pauses), joins them into ``--out`` and prints, per voice, the total, the slowest and
fastest passage against the production voice's measured time, and any passage that failed or came
out empty. Nothing touches the database.

    uv run python scripts/narrate_script_with_voice.py --script 3ab455 \
        --voice en_IN-navgurukul_spicor-medium --out var/samples/law-buddy-full.wav
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import tempfile
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from edutoon.core.config import get_settings  # noqa: E402
from edutoon.providers.tts import synthesize_to_wav_file  # noqa: E402

FIXTURE = (
    Path(__file__).resolve().parent.parent / "tests" / "data" / "measured_narration_2026-10-30.json"
)


async def _main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--script", required=True, help="the end of the script id")
    parser.add_argument("--voice", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    settings = get_settings()
    data = json.loads(FIXTURE.read_text("utf-8"))
    (script,) = [s for s in data["scripts"] if s["script"].endswith(args.script)]
    passages = script["passages"]
    started = time.monotonic()
    ratios: list[tuple[float, int]] = []
    empty: list[int] = []
    total = 0
    fmt = None
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, wave.open(str(out), "wb") as joined:
        for index, (_, measured_ms, text) in enumerate(passages):
            part = Path(tmp) / f"{index}.wav"
            result = await synthesize_to_wav_file(
                voices_dir=Path(settings.PIPER_VOICES_DIR),
                voice_model=args.voice,
                chunks=(text,),
                wav_path=part,
            )
            if result.duration_ms <= settings.PIPER_SEGMENT_END_PAUSE_MS:
                empty.append(index)
            total += result.duration_ms
            ratios.append((result.duration_ms / measured_ms, index))
            with wave.open(str(part), "rb") as piece:
                if fmt is None:
                    fmt = (piece.getframerate(), piece.getsampwidth(), piece.getnchannels())
                    joined.setframerate(fmt[0])
                    joined.setsampwidth(fmt[1])
                    joined.setnchannels(fmt[2])
                joined.writeframes(piece.readframes(piece.getnframes()))
    measured = sum(ms for _, ms, _ in passages)
    ratios.sort()
    print(
        json.dumps(
            {
                "script": script["script"],
                "voice": args.voice,
                "passages": len(passages),
                "empty_passages": empty,
                "total_ms": total,
                "production_voice_ms": measured,
                "ratio": round(total / measured, 3),
                "fastest_passage": [round(ratios[0][0], 3), ratios[0][1]],
                "slowest_passage": [round(ratios[-1][0], 3), ratios[-1][1]],
                "synthesis_seconds": round(time.monotonic() - started, 1),
                "sample_rate": fmt[0] if fmt else None,
                "path": str(out.resolve()),
            }
        )
    )


if __name__ == "__main__":
    asyncio.run(_main())
