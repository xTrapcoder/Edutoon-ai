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
