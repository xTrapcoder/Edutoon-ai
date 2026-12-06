# Owner review checklist - the videos (2026-10-31)

**Nothing here is approved.** Listening and watching approval is recorded only when you say so. None of the files below
is changed by this document; every earlier MP4 is kept as it was (SHA-256 prefixes recorded in `docs/master-checklist.md`).

## Files (open them in any player; all are 1280x720, 30 fps)

| Mode | What it is | Path |
| --- | --- | --- |
| **A** PDF (mutual-funds guide, `en-IN`, 120 s target) | final, unchanged (149.5 s) | `C:\Projects\Edutoon-ai-master\Edutoon-ai-master\apps\api\var\review\acceptance\modeA-enIN-final.mp4` |
| **B v2** keywords (Compound interest; Inflation; Emergency fund) - **the one to review** (regenerated so three unsourced sentences are gone) | new (130.8 s) | `C:\Projects\Edutoon-ai-master\Edutoon-ai-master\apps\api\var\review\acceptance\modeB-keywords-v2.mp4` |
| B original | unchanged, kept for comparison (126.4 s) | `C:\Projects\Edutoon-ai-master\Edutoon-ai-master\apps\api\var\review\acceptance\modeB-keywords.mp4` |
| **C** PDF + keywords - **original** (still contains the two exit-load statements the PDF does not make) | unchanged, kept for comparison | `C:\Projects\Edutoon-ai-master\Edutoon-ai-master\apps\api\var\review\acceptance\modeC-both.mp4` |
| **C v2** PDF + keywords - **regenerated** after the Blocker B fix (same verified claims, new script) | new (184.3 s) | `C:\Projects\Edutoon-ai-master\Edutoon-ai-master\apps\api\var\review\acceptance\modeC-both-v2.mp4` |

The source PDF for A and C: `C:\Projects\Edutoon-ai-master\Edutoon-ai-master\apps\api\var\fresh_inputs\mutual_funds_guide.pdf` (6 pages, 2,358 characters;
keep it open beside the video).

## 1. Listen (needed for the Indian-English voice approval - not done by anyone yet)

Play a minute or more of each of A, B and C v2 with headphones.

| Check | Mode A | Mode B | Mode C v2 |
| --- | --- | --- | --- |
| The accent sounds Indian English, not British or American | | | |
| Every word is clear (try "NAV", "SIP", "expense ratio", "exit load", "diversification", "compound interest") | | | |
| Pace is comfortable for a learner; pauses between sentences feel natural | | | |
| No clipped, repeated, garbled or silent stretch | | | |
| Voice stays the same throughout | | | |

Also say whether you accept this voice **for internal use** (the licence decision is separate: `docs/licensing-review-2026-10-31.md`).

## 2. Watch

| Check | A | B | C v2 |
| --- | --- | --- | --- |
| ZUARI FINSERV logo, top right, readable on every slide | | | |
| Curved blue / red / green footer present and not covered | | | |
| Topic badge top left matches what is being said | | | |
| Text fits its box; nothing cut off; bullets appear one by one | | | |
| Narration and on-screen text say the same thing | | | |
| Diagram slides (A: "Mutual funds" tree; B: none; C v2: none) are readable and correct | | | |

Known limits you will see: most slides are text (few diagrams); a diagram slide has no heading and uses about 40 % of the
frame; one sentence is sometimes split over two bullet boxes (B at about 1:39); a title card can appear blank for a moment while its
text animates in.

## 3. Check the facts against the PDF (this is the part no automated check can do for you)

- **Mode C original** (to see the defect): at **0:17** the "Exit load" slide says "This fee is a percentage of the fund's assets"; at **0:23** "Exit loads reduce the return
  an investor receives". The PDF (page 4) says the first of the expense ratio and the second of a higher expense ratio, **not** of exit loads. At **2:09** "This method allows
  investors to start investing immediately with a full amount" is not in the PDF either.
- **Mode C v2** (the fix): the three statements above are gone. The exit load now says only "a fee charged when units are sold within a set period".
  **But two things in v2 are still not in the PDF, and you should judge them:** at **0:06** "This includes fees for managing the fund, administrative expenses, and
  other operating costs" (the PDF says only "running costs"), and at **1:18-1:27** "offering lower risk but lower returns" (Debt funds) and at **1:27-1:34** "balancing risk and return" (Hybrid funds) (mild extrapolation from the
  risk-and-return table; the section boundaries come from the stored narration durations, so the sentence falls inside that range). They passed the local judge; they are exactly the kind of embellishment the local judge lets through. Say whether you consider them acceptable.
- **Mode B** is a *general-knowledge* lesson (no document): it says so in its first spoken sentence and on its first slides, and nothing in it is checked against a source.
  Judge it as a labelled, unverified lesson only. ("Experts recommend saving at least three to six months of expenses" and the bread example are unsourced.)
- **Mode A**: compare any ten sentences with the PDF. The one coverage oddity: the NAV definition is spoken under "What is a Mutual Fund" (0:34-0:38).

## 4. Record your verdict

| Item | Your answer |
| --- | --- |
| Narration listened to and accepted (A / B / C v2) | |
| Indian-English voice quality accepted (A / B / C v2) | |
| Visual quality accepted | |
| C v2's remaining embellishments acceptable, or not | |
| Which Mode C video is to be kept as the reference | |

Reply with these and I will record them in `docs/master-checklist.md`; "listening approval" stays **pending** until then.

## 5. What was checked technically on 2026-11-01 (not a substitute for any of the above)

Hashes unchanged; each file decodes with no error, has no black span of 0.5 s or more and no silence of 3 s or more (-45 dB); one H.264 High 3.1 video stream
1280x720 at 30 fps and one AAC-LC 22,050 Hz mono stream; video and audio durations agree to within 16 ms (A 149.534 / 149.542 s, B v2 130.800 / 130.800 s,
C v2 184.267 / 184.283 s); Mode C v2 carries one voice, `en_IN-navgurukul_spicor-medium`, on 27 of 27 sections (no substitute); the project page plays each file and its
"Download MP4" gives a byte-identical copy. Peak level reaches 0 dB in all three (mean about -17 dB): listen for any harshness on loud words. Full output:
`apps/api/var/review/acceptance/final-validation-2026-11-01.txt`.
