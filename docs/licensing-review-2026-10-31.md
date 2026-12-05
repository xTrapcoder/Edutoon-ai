# Licensing review for the video pipeline (2026-10-31)

**This is evidence, not a legal opinion, and no legal clearance is claimed.** Final acceptance of every item
below is the owner's decision (or their lawyer's). The voice model was **not changed** by this review; the
Indian-English voice approved by the owner on 2026-10-31 is still the `en-IN` default.

"Internal use" below means the one-company, one-server, own-staff arrangement the project runs in today: no
copy of the software or model leaves the company and nobody outside it uses the service. "External distribution"
means shipping the software, a model file or an installer to others, or offering the service to outside users
over a network.

## What was read, and where

| Fact | Evidence on this machine |
| --- | --- |
| Piper engine: `piper-tts` 1.8.0, GPL-3.0-or-later | package `METADATA` (`importlib.metadata`, 2026-10-31) |
| Voice `en_IN-navgurukul_spicor-medium`: AGPL-3.0 as declared by its source repository `navgurukul-ai-labs/text-to-speech-en-IN-piper` | `docs/indian-voice-approval-pack-2026-10-31.md` (model repository declaration, read 2026-10-31); file `apps/api/var/piper-voices/en_IN-navgurukul_spicor-medium.onnx` (SHA-256 pinned in `domain/tts_voice.py`) |
| FFmpeg 9.0.2, Gyan "full" Windows build, `--enable-gpl --enable-version3`, includes `libx264`, `libx265` | `ffmpeg -version` run 2026-10-31 |
| The renderer encodes video with `libx264` (CRF) and audio with FFmpeg's built-in `aac` encoder | `providers/renderer/ffmpeg_tools.py` (`-c:v libx264`, `-c:a aac`); `ffprobe` of the three MP4s: H.264 High 3.1 + AAC-LC |
| Other components (Pillow MIT-CMU, ONNX Runtime MIT, RapidOCR Apache-2.0, pypdf BSD-3, pypdfium2 BSD-3/Apache-2.0, Noto fonts OFL-1.1, qwen2.5 7B Apache-2.0 per its Ollama licence file, bge-m3 MIT per its Ollama licence file) | `docs/licensing-and-credentials.md` (read 2026-10-18; Pillow/ONNX/RapidOCR/pypdf/pypdfium2 re-read 2026-10-31) |

## Component by component

| Component | Licence | Internal use (as today) | External distribution | Open question for the owner |
| --- | --- | --- | --- | --- |
| **Piper engine** (`piper-tts`) | GPL-3.0-or-later | Running it on the company's own server for its own use creates no distribution; the GPL's obligations attach when a copy is conveyed to someone else | Conveying a product that includes or links Piper brings GPL-3.0 obligations (source, licence text, same licence for the combined work) for that product; running it only as a separate server-side program and delivering only its audio is a different, narrower position that a lawyer should confirm | Is any customer ever to receive Piper, or only audio produced on the company's server? |
| **Indian-English voice model** `en_IN-navgurukul_spicor-medium` | **AGPL-3.0** (declared by the model's repository). *Whether a weights file is a "work" the AGPL attaches to, and whether it reaches the audio it makes, is not settled*; no one on this project has resolved it | AGPL section 13 (network use) applies to a **modified** covered work that users interact with over a network; unmodified, internal use with no outside users is the lowest-risk arrangement. Nothing here is a clearance | Giving the model file to others is distribution under the licence's notice and source terms. Offering a network service to outside users built on a *modified* model triggers section 13. Whether using the unmodified model to generate audio makes the audio, or the application, AGPL is a legal question | Accept AGPL for the model (internal use), take legal advice before external use, or choose a permissively licensed Indian-English voice (none was found, which is why this one was approved) |
| **FFmpeg 9.0.2 (this build)** | GPL-3.0 as built (`--enable-gpl --enable-version3`); contains GPL libraries | Using an installed FFmpeg as an external program on the company's own machine is the common arrangement and conveys nothing | Shipping this FFmpeg build (or a product containing it) with the product conveys GPL-3.0 software: source offer and licence text. A different build (LGPL, without x264/x265) changes this | If the product is ever shipped, which FFmpeg build ships with it? |
| **x264 (`libx264`)** | GPL-2.0-or-later (the x264 project's licence; compiled into this FFmpeg, hence the GPL build) | As FFmpeg above | A commercial licence from the x264 developers is the usual alternative to GPL compliance | Same |
| **AAC audio** (FFmpeg built-in `aac` encoder, AAC-LC) | The encoder is part of FFmpeg (licence follows the build); the *format* is covered by patent licensing (AAC patent pools) | Patent licensing is a separate question from the code licence; whether internal training videos need any is for the owner's counsel | Distributing AAC encoders/decoders or charging for AAC content may need patent licences | Do any customers receive AAC files or encoders? |
| **H.264** | The format is covered by patent pools (MPEG LA / Via LA family). **Not settled by choosing x264**: an open-source encoder does not grant patent rights | Same remark | Same remark; some pools exempt free internet video, terms differ and change | Same |
| Models (`qwen2.5:7b-instruct` Apache-2.0, `bge-m3` MIT per the packages' licence files) | as stated | Fine as checked (not cross-checked upstream) | Apache-2.0/MIT notices must travel with redistributed weights | none for internal use |
| Noto fonts, Pillow, ONNX Runtime, RapidOCR, pypdf, pypdfium2 | OFL-1.1 / MIT-CMU / MIT / Apache-2.0 / BSD | Permissive | Keep notices (`OFL.txt` ships with the fonts) | none |

## Internal use versus external distribution, in one line each

- **Internal, today (one company, own server, own staff, nothing shipped):** no distribution event occurs for Piper, FFmpeg or
  x264; the AGPL's network clause is about *modified* works offered to others; the patent question for H.264/AAC is a
  counsel question even here. This is the least-risk reading, not a clearance.
- **External (customers get software, a model file, an installer, or outside users use a hosted service):** GPL-3.0 (Piper,
  FFmpeg build), GPL-2.0-or-later (x264), AGPL-3.0 (voice) and the H.264/AAC patent licensing all need review before the first
  external user. Nothing in this repository settles them.

## What the owner needs to decide (nothing was decided or changed here)

1. Accept the AGPL-3.0 voice for **internal use only**, or require a legal opinion first, or replace the voice.
2. Whether the product will ever leave the company's own server; if so, a licence review of Piper, FFmpeg/x264 and the voice.
3. Whether the H.264/AAC patent position needs counsel for the intended audience.
4. Which FFmpeg build (if any) is to be shipped.

The voice model, the encoder settings and every generated MP4 are unchanged by this document.

## Re-verification on 2026-11-01 (what was checked again, and what could not be)

| Item | Result | Evidence |
| --- | --- | --- |
| Piper engine licence | **GPL-3.0-or-later confirmed** for the installed `piper-tts` 1.8.0, and upstream (`OHF-Voice/piper1-gpl`) states GPL-3.0. Earlier Piper releases (`rhasspy/piper`) were MIT; that is a history note, not a recommendation to switch engines | `importlib.metadata` on this machine; the upstream repository page (read 2026-11-01) |
| Voice `en_IN-navgurukul_spicor-medium` licence | **AGPL-3.0 confirmed** from the model card's licence field on Hugging Face (`navgurukul-ai-labs/text-to-speech-en-IN-piper`). Correction: the voice is hosted on **Hugging Face**; the GitHub address in some earlier notes returns 404. File size and SHA-256 match the pin in `domain/tts_voice.py` (63,516,050 bytes, `e19debae...`) | model card read 2026-11-01; `apps/api/var/piper-voices/` |
| Voice metadata | Piper 1.3.0 model, one speaker, 22,050 Hz, espeak `en-us` phonemes, fine-tuned from LJSpeech on an Indian-English corpus ("spicor") | the voice's `.onnx.json` and the code comment in `tts_voice.py` |
| FFmpeg build | **`--enable-gpl --enable-version3 --enable-libx264`** (Gyan full build 9.0.2), no `--enable-nonfree`, no `libfdk_aac` (the encoder in use is FFmpeg's built-in `aac`) | `ffmpeg -version`, `ffmpeg -encoders` |
| FFmpeg obligations | FFmpeg is LGPL by default; enabling GPL parts makes the *build* GPL, and its legal page names libx264 as a GPL library to avoid when an LGPL build is wanted. Its legal page says it does not know whether it uses patented algorithms and that commercial products may face codec licence fees | https://ffmpeg.org/legal.html (read 2026-11-01) |
| H.264 / AAC patents | Patent pools exist (Via LA runs AVC/H.264 and AAC programmes). Reported terms are that internal / personal use and free internet video have been treated differently from commercial streaming, and Via LA now publishes streaming-fee categories. **Not settled by anything in this repository**; current terms were not obtained and are for the company's counsel | Via LA programme pages found by search (summary only; terms not read in full) |

**Not verified, and why it matters for the decision:** (1) the licence of the **training data** of the Indian-English voice (the "spicor" corpus): the model card states the model's licence, not the data's;
(2) the licence of the fallback British voice `en_GB-cori-medium` as published by `rhasspy/piper-voices` (its own model card, not read today); (3) whether a weights file is a work the AGPL attaches to,
and whether it reaches the audio; (4) any current Via LA fee that could apply to a company-internal training portal.
**No legal clearance is claimed, the voice model and its configuration were not changed, and the voice WAV samples (`Claude outputs/`, `apps/web/public/qa-voice-samples/`) are still not in Git.**


## Re-verification on 2026-11-03 (items that were open on 2026-11-01)

| Item | Result | Evidence |
| --- | --- | --- |
| Fallback British voice `en_GB-cori-medium` | The model card (`rhasspy/piper-voices`, `en/en_GB/cori/medium/MODEL_CARD`) names its data as about 24 hours of LibriVox recordings and calls them public domain; the repository's licence tag is MIT, and the card itself states no separate model licence. Not legal advice; whether the tag covers this voice file is for counsel | model card read 2026-11-03 |
| Indian-English voice training data | **Still not established.** The Hugging Face card for `navgurukul-ai-labs/text-to-speech-en-IN-piper` declares AGPL-3.0, carries an `ljspeech` tag and a `rhasspy/piper-voices` base-model tag, and names no dataset or data licence. The "spicor" corpus and its terms are not documented on the card | model card read 2026-11-03 |
| Piper engine | The upstream repository `OHF-Voice/piper1-gpl` declares GPL-3.0 (`COPYING`); its page says nothing about the licence of voices. Installed `piper-tts` 1.8.0 (metadata: GPL-3.0-or-later) | repository page read 2026-11-03; `uv pip show piper-tts` |
| FFmpeg build | Unchanged: `--enable-gpl --enable-version3 --enable-libx264 --enable-libx265`, no `--enable-nonfree`, no `libfdk_aac`; the encoder in use is the built-in `aac` | `ffmpeg -version` 2026-11-03 |

Remaining open (unchanged, for the owner or counsel): the Indian-English voice's data licence, whether AGPL reaches a weights file or the audio it makes, H.264/AAC patent terms for an internal training portal,
and which FFmpeg build would ship. **No legal clearance is claimed.** The voice WAV samples stay out of Git.

## Consolidated assessment, 2026-11-03

**Evidence, not legal advice. No clearance is claimed and nothing below is a decision.** Verified means read from the installed software or the upstream page on the date shown; interpretation is labelled as such.

### A. Software and artefact licences (verified)

| Component | Declared licence | Source of the fact |
| --- | --- | --- |
| Piper engine `piper-tts` 1.8.0 | GPL-3.0-or-later | installed package metadata; upstream `OHF-Voice/piper1-gpl` declares GPL-3.0 (2026-11-03) |
| Voice `en_IN-navgurukul_spicor-medium` (model file) | AGPL-3.0 | Hugging Face model card licence field, `navgurukul-ai-labs/text-to-speech-en-IN-piper` (2026-11-01, 2026-11-03) |
| Voice `en_GB-cori-medium` (fallback; not the default for `en-IN`) | repository tag MIT; the card names LibriVox recordings, described there as public domain | `rhasspy/piper-voices` model card (2026-11-03) |
| FFmpeg 9.0.2 (Gyan full build) | GPL-3.0 as built: `--enable-gpl --enable-version3`, includes libx264 and libx265, no `--enable-nonfree`, no libfdk_aac | `ffmpeg -version` (2026-11-03) |
| x264 | GPL-2.0-or-later (project licence; a commercial licence is the usual alternative) | not re-read upstream today |
| Pillow, ONNX Runtime, RapidOCR, pypdf, pypdfium2, Noto fonts, qwen2.5:7b, bge-m3 | permissive (MIT-CMU, MIT, Apache-2.0, BSD, OFL-1.1) | `docs/licensing-and-credentials.md` |

### B. Training-data provenance (unverified, and not implied by A)

**The AGPL-3.0 on the Indian-English voice is the licence of the model file. It does not establish that the speech recordings used to train or fine-tune it were licensed for that use, or for redistribution of a model derived from them.**
The model card names no training dataset and no data licence. The file name (`dataset=spicor`, `base=ljspeech`) and the `ljspeech` tag are labels the publisher chose; they are not licences, and nothing was inferred from them. The rights of the
"spicor" speech data, and of the base model's data, are **unknown**. The existence of a downloadable model, its file name and its licence field are not evidence of those rights. The Cori voice's provenance is documented better (public-domain LibriVox audio per its card) but was not independently audited.

### C. Codec and patent considerations

The renderer uses `libx264` (H.264 High) and FFmpeg's built-in `aac` encoder (AAC-LC); the FFmpeg build in use is GPL. Code licences and patent licences are separate questions: choosing an open-source encoder does not grant patent rights, and H.264 and AAC are covered by patent pools
(Via LA programmes). Current fee terms were **not obtained**; whether an internal training portal needs any licence is a question for counsel. FFmpeg's own legal page says it does not know whether it uses patented algorithms.

### D. Distribution scenarios (what each would involve; interpretation, not conclusions)

| Scenario | What changes |
| --- | --- |
| Internal company use (own server, own staff, nothing shipped) | No copy of Piper, FFmpeg or the voice leaves the company, so the copyleft conveyance obligations are not triggered on the usual reading; the training-data and patent questions remain open even here |
| Educational or portfolio demonstration (showing the MP4s) | Showing generated video is not distribution of the software or the model; the audio's relationship to the voice's training data is the open point in B |
| External distribution (installer, container image, source, hosted service for outside users) | GPL-3.0 (Piper, this FFmpeg build), GPL-2.0-or-later (x264) and AGPL-3.0 (voice) obligations apply to what is conveyed or, for AGPL, offered over a network in modified form; counsel should review before the first external user |
| Commercial distribution | As above plus H.264/AAC patent licensing and the training-data rights in B; a commercial x264 licence or a different encoder build may be needed |
| Redistribution of model artefacts (the `.onnx` files, the voice WAV samples) | The voice file's AGPL notice and source terms apply, and B is unresolved. **The voice WAV samples stay out of Git** until the owner decides |

### E. Owner decision record (blank - the owner has not decided)

| Outcome | Meaning | Status |
| --- | --- | --- |
| 1. Internal-use-only approval, external distribution deferred | Keep `en_IN-navgurukul_spicor-medium` for company-internal use and demonstrations; no distribution of software, model or samples | **Not selected** |
| 2. Hold pending legal review | Pause use of the Indian-English voice until counsel has reviewed A-D (the British voice stays available, labelled) | **Not selected** |
| 3. Replacement voice or component | Adopt a voice or encoder whose licence and data provenance have been independently verified | **Not selected** |

Decision, date and who decided: ______________. Nothing in the repository was changed by this assessment: the voice, the encoder settings and every generated MP4 are as they were.
