# Animated presenter - investigation and decision (2026-10-31)

Time-boxed. **Decision: no genuine lip-synced presenter can be shipped on this machine under the
owner's constraints (free, local, no cloud). Row 12 stays FAIL. The existing opt-in pilot is kept
and described honestly.**

## What exists (verified by reading the code, `providers/renderer/presenter.py`)

A teacher figure **drawn by code** (no image asset, no third-party terms), opt-in
(`RENDER_PRESENTER_ENABLED`, default off), landscape only, in a gutter of its own so it never covers
content. It **points** towards new content for the first ~2 s of each scene and **blinks**. It is
**not lip-synced** and does not act out content. A video made with it off is byte-for-byte the
video made before it existed (the presenter id is part of a chunk's fingerprint only when on).

Not claimed: lip synchronisation, speech-driven animation, any "AI avatar".

## Candidates considered (open source, runnable locally)

Machine: Intel i7-12700H, 15.7 GB RAM, **RTX 3050 Ti Laptop GPU with 4 GB VRAM**, about 19 GB free
on C: (96 % used; an earlier disk-full incident stopped PostgreSQL).

| Approach | Licence (code / weights) | Needs | Verdict |
| --- | --- | --- | --- |
| Wav2Lip | research / non-commercial weights | GPU, PyTorch (3-4 GB), face video | Licence rules it out for a company product |
| SadTalker | Apache-2.0 code; third-party weights with their own terms | 4-6 GB VRAM recommended, PyTorch, several GB of weights | Does not fit 4 GB VRAM comfortably; CPU is minutes of compute per second of video, so a 10-minute video is impractical |
| MuseTalk | MIT code; weights with their own terms | 6-8 GB+ VRAM recommended | Does not fit 4 GB |
| LivePortrait | MIT code; face-detector weights non-commercial | GPU, PyTorch | Licence of a dependency rules it out; it also animates a photo, it does not lip-sync to audio |
| Rhubarb-style phoneme mouth shapes on the drawn figure | MIT | CPU only, small | Feasible in principle (needs a phoneme/viseme track from the Piper audio) - see below |

Every neural option needs several GB of PyTorch and model weights downloaded from the internet
(more disk than is safely free, and each needs the owner's licence review), and none can be run to a
10-minute, 720p30 video in the time a render currently takes (about 100 s for 25 minutes of slides).

## The one feasible next step (not built, so not claimed)

Drive the **drawn** figure's mouth from the narration audio: compute a short-time loudness envelope
of each segment's WAV (Piper writes 22.05 kHz mono) and map it to three or four mouth shapes. That is
"mouth movement timed to the speech", not phoneme lip-sync, and must be labelled so. It needs the
audio at plan time (today the plan is built from metadata only) and a per-chunk envelope digest in
the chunk fingerprint so cached chunks stay correct - a contained but real change to the render plan
(`domain/render.py`, `services/render.py`) and about a day with tests. Not done in this pass because
it would touch the fingerprinting that the 600 s ceiling and chunk cache depend on, with the final
verification still outstanding.

## Status

- Genuine animated, lip-synchronised presenter: **not implemented, BLOCKED by hardware (4 GB VRAM),
  licences and disk**, not by engineering effort alone.
- Pilot (pointing and blinking, no lip-sync): exists, opt-in, off by default, labelled as a pilot.
- Row 12: **FAIL** (no lip-sync); the pilot does not change that.
