# Blocker B - unsupported exit-load statements in Mode C: trace, cause, fix (2026-10-31)

**Status of this document:** what was traced and measured, with what was and was not shown. The fix is a
*safety guard*, not proof that grounding is reliable (see "Limits").

## 1. The failure

Mode C (`mutual_funds_guide.pdf` + keywords, QA project `01a1919e-95f7-70f1-a3ea-54c9749ec850`) narrated, and
showed on the "Exit load" slide, two statements that the PDF does not make about the exit load. Page 4 of the PDF
(one source passage in the database):

> The expense ratio is the annual fee a fund charges to cover its running costs, shown as a percentage of the
> fund's assets. A higher expense ratio reduces the return an investor receives. Some funds charge an exit load, a
> fee taken when units are sold within a set period after they were bought.

| Statement as narrated | What the page says |
| --- | --- |
| "This fee is a percentage of the fund's assets and is deducted when units are sold." (script segment 3) | "shown as a percentage of the fund's assets" is said of the **expense ratio**. Nothing about an exit load being a percentage or "deducted". |
| "Exit loads reduce the return an investor receives upon selling their units." (segment 4) | "A higher **expense ratio** reduces the return an investor receives." Nothing says this of exit loads. |

A third sentence, "This method allows investors to start investing immediately with a full amount" (segment 22, lump
sum), was the writer's own addition: the claim behind it says only that an investor can put in a single amount at once.

## 2. Trace through the pipeline (from the database, read-only)

1. **Extraction** (`services/claim_extraction`): the local 7B model proposed both claims for the topic "Exit load".
   It built them from the two neighbouring sentences, putting the exit load where the expense ratio was.
2. **Verification** (`services/evidence.verify_claim`): the judge (`qwen2.5:7b-instruct`) returned `supported`
   and cited the single page-4 passage. Its stored rationale is itself wrong: *"Passage [p1] states that an exit
   load is a fee taken when units are sold ..., and it is a percentage of the fund's assets."*
3. **The two deterministic guards that existed did not fire.** Reproduced on the stored claims
   (`scripts` scratch run, output below): citation coverage 0.89 and 0.78 (floor 0.5) and no missing name or figure.
   Both guards compare a claim's *words* with the cited *passage*; every word was on the page.
4. **Script generation** (`services/scripts`, `claim_backing.keep_backed_claims`): the same coverage rule kept the
   claims, so the writer was offered them as verified.
5. **Sentence check** (`services/narration_support`): the sentence judge compares each sentence with the claims it may
   rest on; the sentences matched their (wrong) claims, so they passed. The writer-added lump-sum sentence has an
   explanatory cue ("allows"), so it got the stricter second opinion - which also passed it.
6. **Narration, storyboard and render** carried them: segment 3's scene "This fee is a percentage" is on screen.

**Why the judge said "supported":** a 7B model shown a whole page and a claim approves on the strength of the
familiar subject and the matching vocabulary, and attributes a neighbouring sentence's predicate to the subject it
was asked about. The model's own written rationale shows it did so. Evidence attribution at the *sentence* level,
and the claim's *subject*, are not something the verification layer checked.

## 3. What was tried, with what it showed

All measured on the 1,131 `supported` claims with citations in the QA database (real runs, 19 projects).

| Candidate rule | Result | Decision |
| --- | --- | --- |
| Every claim word must be in one source sentence | Flags about 42 % of supported claims, most of them correct summaries of two or three consecutive sentences ("Blood makes two circuits: pulmonary and systemic.") | Rejected: would erase most legitimate teaching |
| Subject's sentence must hold >= 50 % of the predicate | Flags 22 % (250); a hand-read sample showed many were correct paraphrases ("Mutual funds offer diversification") | Rejected: cannot tell paraphrase from splice |
| Ask the local 7B, with only the subject's sentence and the donor sentence, whether they are about the same subject | Answered "not stated / not the same subject" for 11 of 12 hand-labelled cases, right and wrong alike (all three bad ones and eight of the nine good ones got the same verdict) | Rejected: no discrimination at this size; not used |
| **Splice rule (adopted, `domain/claim_attribution.py`)**: the claim's subject is located in the source; the words the subject's own sentence lacks (two or more, and under 75 % of the predicate held) are found in a *different* sentence whose own subject the claim never names | Flags 8.7 % (94 of 1,080 judged). **Mode C: exactly the two exit-load claims plus an "ELSS" claim the PDF never mentions (3 of 49).** Mode A: 1 of 69 (not narrated) | Adopted |

Why the adopted rule separates them: a summary of several sentences names what its other sentences are about
("pulmonary"); a splice does not ("expense ratio" appears nowhere in "Exit loads reduce the return ...").

## 4. The fix (what changed)

- `domain/claim_attribution.py` (new, pure): `spliced_claim`, `splice_rationale`. Continuation sentences ("It ...",
  "Each ...", "Once ...", "Next, ...") are read with the sentence before; a heading line is not a sentence.
- `services/evidence.verify_claim`: a claim the judge approved that the rule flags is stored `partially_supported`
  (its citation and the judge's words kept, the finding appended), exactly as the existing entity and citation guards do.
- `services/claim_backing.keep_backed_claims` (read side): claims already stored as `supported` before the rule existed
  are left out of a script (they stay in the append-only ledger untouched). This is what blocks Mode C's stored claims
  without re-running extraction.
- `domain/narration_support.unstated_additions` + `services/narration_support.judge_sentence`: an explaining sentence
  (a cause/purpose/effect cue) that is mostly (>= 60 %, >= 3 words) words no claim contains is not read out, whatever the
  judge said. Measured: 5 % of 962 real sentences add this much. The sentence is then rewritten once and, failing that,
  removed or replaced by the claims themselves (the existing mechanism).

## 5. Reproduction and proof

Stored Mode C claims, **old guards vs production read-side guard** (`repro_backing.py`, read-only):

```
OLD guards: citation coverage 0.89 (floor 0.5) entities missing () -> PASS (kept supported) | The exit load is a percentage ...
OLD guards: citation coverage 0.78 (floor 0.5) entities missing () -> PASS (kept supported) | Exit loads reduce the return ...
NEW read-side guard: kept 47 left out 3
   LEFT OUT: The exit load is a percentage of the fund's assets and is deducted when units are sold.
   LEFT OUT: Exit loads reduce the return an investor receives upon selling their units.
   LEFT OUT: Expense ratio is the annual fee charged by ELSS funds, reducing returns.
```

Regression tests (all in `apps/api/tests`): `test_domain_claim_attribution.py` (the exact page and both claims; the
page's own genuine claims stay supported; five similar subject-swap cases; continuation, summary, heading, possessive and
no-passage cases), `test_evidence_service.py` (the judge returning `supported` with its real rationale is downgraded;
a true exit-load claim stays supported; equity/debt swap), `test_claim_backing.py` (stored supported claims left out),
`test_narration_support.py` and `test_script_support_check.py` (the lump-sum sentence is removed even if the judge passes it).
One existing fixture (`test_script_support_check.py` `CLAIM`) was extended so that its own "fair" sentence ("Closed stomata
let in less carbon dioxide") is built from words its claim contains; no assertion was loosened.

The regenerated Mode C video is documented in `docs/master-checklist.md`.

## 6. Limits (stated plainly)

- **Grounding is not claimed to be fully reliable and the design does not guarantee an unsupported claim cannot pass.**
  The rule catches *spliced* claims. It does not catch a claim that is wrong without borrowing from another sentence, a
  splice whose donor sentence's subject word the claim happens to use, or an extractor/judge error of a different kind.
- **Named limitation: narration embellishment beyond claim text.** Mode C v2 still has writer-added explanatory words (e.g. "administrative expenses" for the PDF's "running costs").
  This is not a residual of this fix: here the script writer, not the extractor, adds the words, and word-overlap grounding cannot separate them from fair paraphrase because the
  added words very likely occur elsewhere in the document (a cue-less novelty rule was measured and rejected for that reason). It is a structural limit of lexical grounding at this layer.
- Mode A was not re-rendered because the rule flags 1 of 69 of its claims and that claim was never narrated.
- About 3 % of stored claims (the correct paraphrases of two adjacent sentences that name neither subject) are now held out of
  scripts; that is a deliberate cost - when uncertain, a claim is not narrated as verified.
- The verification layer still depends on a free local 7B judge. A stronger or paid model was not used (owner's constraint).
- Not verified: real-model behaviour on documents other than the 19 stored runs; nobody has read a regenerated video against its source.

## 7. Narration embellishment: re-investigated on 2026-11-01 (no rule adopted)

**Question:** is there a safe, deterministic rule that catches writer-added explanatory words ("administrative expenses" for the PDF's "running costs") without removing fair paraphrase?

**Measured** on every narrated sentence of every stored PDF/text script in the QA database (1,042 sentences of four content words or more, 38 scripts), comparing each sentence's content words (5-letter prefix
match) with the **whole source document**, not only the cited claims (the strictest available evidence):

| Words absent from the entire source | Sentences |
| --- | --- |
| at least 1 | 453 (43 %) |
| at least 2 | 277 (27 %) |
| at least 3 | 151 (14 %) |
| at least 4 | 70 (7 %) |

Reading the flagged sentences by hand: almost all are fair paraphrase, signposts or closings ("Today, we will learn about ...", "That brings us to the end of this lesson", "A mutual fund collects money from
multiple investors" for "pools money"), plus ordinary connectives. The genuine embellishments sit in the same bands as the fair ones: in Mode C v2 the sentence at 0:06 has 2 absent words ("administrative", "operating"),
while in the same script the fair sentences "Today, we will learn about mutual funds" and "A mutual fund collects money from multiple investors to invest in a variety of securities" have 3 absent words each. A rule narrowed to **enumerations** ("includes", "such as"; 94 sentences) was also read: its sentences with two or more
absent words include a second occurrence of the same embellishment ("operating costs, such as management and administration", another project) and a writer-invented example ("such as paying for a vacation"), but also
fair ones ("For example, home loans are used to purchase or build a house", "such as buying groceries"); of the eleven it would flag, about half are correct. Any threshold chosen from eleven sentences would be fitted to them.

**Decision:** no code change. A rule here would either miss the cases (loose threshold) or remove correct teaching (tight one), the same outcome as the earlier cue-less novelty rule, and an additional LLM judge was
ruled out (section 3: no discrimination at this size; and no unvalidated judge may be added). **The limitation stands as written:** the deterministic guards compare vocabulary, not propositions; the only semantic check is the free local 7B judge.
The writer's habit of adding a short explanatory clause is real and recurs across projects, so a person must read a script against its source.

**Exact affected examples (Mode C v2, `modeC-both-v2.mp4`, section times from the stored narration durations):** 0:06.6-0:14.3 "This includes fees for managing the fund, administrative expenses, and other operating costs"
(the PDF says only "running costs"); 1:18.0-1:27.2 "... offering lower risk but lower returns" (Debt funds); 1:27.2-1:33.7 "... balancing risk and return" (Hybrid funds).

