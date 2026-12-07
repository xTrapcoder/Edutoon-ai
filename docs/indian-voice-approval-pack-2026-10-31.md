# Indian-English voice - owner approval pack (2026-10-31)

**Status: PENDING OWNER APPROVAL.** Nothing in this pack is a human listening result. The British
voice stays the default; this pack is for the owner to decide with.

## The candidate

| | |
| --- | --- |
| Voice id in the code | `en_IN-navgurukul_spicor-medium` (`domain/tts_voice.py`, `KnownVoice`) |
| Source | `navgurukul-ai-labs/text-to-speech-en-IN-piper`, file `en_IN-dataset=spicor-english-base=ljspeech-epochs=1089.onnx` |
| Format | Piper ONNX, single speaker, 22,050 Hz mono (same as the current voice) |
| Licence of the model | **AGPL-3.0** (declared by the model's repository) |
| Model hash | verified when downloaded (`scripts/download_piper_voices.py`) |

## How the product labels voices (verified by tests, 2026-10-31)

- `PIPER_VOICE_EN_IN` defaults to `en_GB-cori-medium` with `PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE=true`:
  an `en-IN` project is narrated by the **British** voice and **labelled as a substitute**, never as
  Indian English. British English is never labelled Indian.
- To adopt the Indian voice the owner sets, in the API's `.env`:
  `PIPER_VOICE_EN_IN=en_IN-navgurukul_spicor-medium` and `PIPER_EN_IN_IS_TEMPORARY_SUBSTITUTE=false`.
  Until both are set, nothing changes. Voice tests: 43 pass (`pytest -k voice`).

## Objective checks on the four A/B samples (`apps/api/var/samples/voice-ab-2026-10-30/`)

Measured 2026-10-31 with a script (WAV read, 25 ms frames; silence is a frame under -40 dBFS).

| Sample | Voice | Length | Loudness (RMS) | Silence share | Longest silence | Clipped samples |
| --- | --- | --- | --- | --- | --- | --- |
| A1 `heart-en_GB-cori-medium.wav` | British | 32.7 s | -16.3 dBFS | 25 % | 0.83 s | 0.001 % |
| A2 `heart-en_IN-navgurukul_spicor-medium.wav` | Indian | 35.0 s | -16.8 dBFS | 17 % | 0.62 s | 0.001 % |
| B1 `technical-en_GB-cori-medium.wav` | British | 41.7 s | -16.1 dBFS | 20 % | 0.85 s | 0.001 % |
| B2 `technical-en_IN-navgurukul_spicor-medium.wav` | Indian | 41.6 s | -16.4 dBFS | 10 % | 0.58 s | 0.001 % |

What this says: both voices are at the same format and level and neither is damaged. It does **not**
say how either sounds. The Indian voice leaves fewer pauses (the project's pace setting,
`PIPER_LENGTH_SCALE` 1.15 and the sentence/passage pauses, was calibrated on the British voice), so
if it is adopted its pace should be listened to and, if needed, tuned for it.

**Not verified:** pronunciation of technical terms and acronyms by the Indian voice, a full video with
it (only narration samples exist, including a Law Buddy v3 narration), and audio/video sync with it
(sync is a property of the renderer, which takes durations from the measured audio, so it should
hold, but it has not been measured with this voice).

## What the owner needs to do

1. Listen to **A1 vs A2** and **B1 vs B2** (the files are in the folder above; copies labelled
   BRITISH / INDIAN are in `Claude outputs/`).
2. Decide whether A2/B2 is good enough: intelligibility, naturalness, technical terms.
3. Make the licence decision below, informed.

## AGPL-3.0 - what it can mean here (not legal advice)

> **Correction, 2026-11-03.** AGPL-3.0 is the licence the model's Hugging Face card declares for the *model file*. It does not establish the rights in the speech data the model was
> trained or fine-tuned on: the card names no dataset and no data licence, and the file name (`dataset=spicor`, `base=ljspeech`) is a label, not a licence. Training-data provenance is **unverified** (see
> `docs/licensing-review-2026-10-31.md`, "Consolidated assessment, 2026-11-03"). The approval above is a decision about sound quality, not about licensing.

- AGPL-3.0 is a strong copyleft licence. Its distinctive clause (section 13) says that if you **modify**
  covered work and let people **interact with it over a network**, you must offer them the
  corresponding source of your modified version.
- The model is a weights file (ONNX). Whether AGPL attaches to the weights, to the audio it produces,
  or to software that merely loads it is **not settled law** and differs between lawyers. Common
  readings: (a) using an unmodified model to generate audio does not make the audio or the rest of the
  product AGPL; (b) shipping the model file to customers is distribution and carries the licence's
  notice and source obligations for that file; (c) modifying the model and serving it over a network
  triggers section 13 for the modified model.
- Piper itself (the runtime, `piper-tts`) is GPL-3.0-or-later; its distribution terms were already an
  open question (see `docs/licensing-and-credentials.md`). The voice adds a second copyleft licence.
- Practical options: (1) keep the British voice (no new obligation); (2) adopt the Indian voice for
  an **internal** deployment only; (3) take legal advice before any customer-facing distribution;
  (4) look for a permissively licensed Indian-English voice.

## Recommendation

Do not change the default until a person has listened and legal has been asked about (b) and (c).
Both A/B pairs are ready; the switch is the two settings above and is reversible.
