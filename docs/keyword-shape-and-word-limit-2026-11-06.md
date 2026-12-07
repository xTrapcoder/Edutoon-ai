# Keywords Only: keyword shape, and the 500-word script limit (2026-11-06)

## What happened

The keywords-only project "Data Science" (`01a1a200-9574-725a-b28f-d6843c7180a0`, 8-minute target) held
**200 accepted "keywords"**. They were comma-separated fragments of an encyclopaedia article
("Data science is an interdisciplinary academic field[1] that uses statistics", "and analysis.[19]",
"Bock", ...). Its script (generated 2026-11-04) came out as 77 one-sentence passages and **937 words**,
including unrelated sentences about beer.

## Root cause

**The Keywords Only input accepted article passages as individual keywords.** Nothing checked the
*shape* of a keyword - only that it was non-empty, at most 120 characters, and that there were at most
500 of them. A pasted article, split at commas, satisfied all of that.

This is a **product-design consequence, not user error**:

- Raising the keyword limit from 200 to 500 made a bulk paste of an article easier to accept in full.
- The three-mode input decision (PDF, keywords, PDF + keywords; pasted text no longer offered) left
  **Keywords Only as the only bulk text field** in the wizard. Someone with existing text content has no
  mode for it, and the keyword box was the nearest place to put it.

## Classification of the unrelated "Bock beer" content

It is the **expected consequence of accepting malformed keyword input in a general-knowledge project**
(a keywords-only lesson is written from the model's general knowledge and says so aloud). It is **not**
a new document-grounding defect and is not a separate blocker: with no document, there is nothing to
ground against, and a "topic" named "Bock" is taught as asked. Fixing the input fixes the symptom.

## The fix (primary): keyword shape

- A keyword is **a word or a short phrase of at most 6 words** (`MAX_KEYWORD_WORDS`).
- The limit is applied **to each entry on its own**, after the existing comma / semicolon / new-line
  splitting - never to the whole input.
- An entry over the limit is **refused whole - never shortened, never silently dropped.**
- Both sides enforce it:
  - **API:** `domain.topic_tree.normalise_user_keywords` (`POST /v1/projects/{id}/topics`). All entries
    are checked first; the request is refused as a whole (400, nothing stored) with the owner's message and
    `error.details = {reason: "keyword_too_many_words", entries: [...]}` naming every offending entry.
  - **Web:** `wizard-model.ts` (`mergeKeywords`, `overlongKeywordEntries`) and `keyword-input.tsx`. The
    entries to correct are listed on screen with their word counts; valid entries of a mixed paste are
    added, the invalid ones stay in the box; the Add button and the wizard's Next are blocked while one
    is there.
- Message shown (the same sentence on both sides):

  > EduToon Keywords Only accepts keywords and short phrases, not paragraphs or article passages. If you
  > want to create a lesson from existing content, upload your PDF instead.

- Words are counted by one method: runs of non-whitespace, whitespace being what JavaScript's `\s`
  matches (`domain.script_words.count_words`; `keywordWordCount` / `wordCount` in the web app; shared
  cases in `apps/api/tests/data/word_count_cases.json`).

**Known limit of a shape rule.** It is deterministic, so a fragment of six words or fewer ("scientific
computing", "Modern usage", "In 2012") is, by itself, a legal keyword. A paste of an article split at
commas therefore loses its long fragments but can keep its short ones. The rule stops paragraphs and
sentences; it does not judge relevance.

## The 500-word script limit: a resource guard, not the fix

`MAX_SCRIPT_WORDS` (production default **500**; `domain.script_words`) is kept as a separate resource
guard - see `apps/api/README.md`, "The 500-word limit". It bounds what any script can cost to narrate,
store and render. **It does not fix the malformed-keyword problem** and must not be read as doing so:
a 500-word script built from nonsense topics is still a script about nonsense topics.

- The production default stays 500 (`Settings.MAX_SCRIPT_WORDS`). `tests/test_script_word_limit.py ::
  test_the_production_default_of_500_words_is_what_runs_when_nothing_overrides_it` runs a generation with
  no override at all.
- The test suite's `tests/conftest.py` sets `MAX_SCRIPT_WORDS=100000`, because older tests pad one
  passage to a five-minute target; any fixture that needs another limit sets it explicitly.
- No script over the configured maximum can be saved as ready (`attach_draft(max_words=...)` reads the
  stored text back and rolls back) or approved (`approve_script` returns 409).

## Revision: the first 500 words, and the 937-word draft that stayed visible

**How the limit is enforced (owner's revision, 2026-11-06).** A script over the limit keeps its **first
500 words, in their original order, and nothing after them** (`domain.script_words.truncate_to_word_limit`).
No topic or passage is selected, reordered, rewritten, summarised or added; the passage the limit falls in
is cut straight after its 500th word (punctuation and spacing up to that word untouched, no partial word);
a script of exactly 500 words is unchanged. The limit no longer changes planning - the earlier approach
(planning for a shorter lesson, then leaving out passages, topics and sentences) was removed because it chose
content. Consequence worth knowing: a long target is written in full and then cut, so the lesson may end
mid-sentence and without its closing.

**Why the 937-word draft was still shown as "Ready for your review" (root cause).** Two things, both
verified:

1. *The running API predated the limit.* The API process on :8000 had been started before the word-count
   code was in the files, and a Python server does not reload: its live OpenAPI schema had no `word_count`,
   `word_limit` or `over_word_limit` fields on a script, so the page had nothing to judge the draft by.
   **A restart is needed** (stop/start the app) for any server-side change to apply.
2. *The limit only guarded two doors.* It was enforced when a script was generated and when approval was
   attempted. A draft stored earlier was simply a `draft`, which the pipeline shows as "Ready for your
   review" (the job had succeeded - it was waiting for the person, not stuck), and the narration,
   storyboard and render routes never looked at word counts.

**What now happens to a script already stored over the limit** (`services/script_word_limit.py`): it is kept
exactly as it is (never edited, cut or deleted), measured from its stored text on every read, and refused
approval, narration, storyboard and render with a 409 (`details.reason = script_over_word_limit`) - at
enqueue and again when the worker runs. The script views carry `over_word_limit` and a one-line message; the
web app shows "Over the 500-word limit — regeneration required", disables approval and offers no later stage.
A replacement is generated only when the owner asks for one.

## Not changed

- No new input mode; the removed pasted-text mode is not reopened. The `source_type: text` API
  compatibility path for existing projects is intact.
- No existing project, topic, claim, script or video was changed or deleted. The "Data Science" project's
  200 topics and its 937-word draft are as they were; the draft cannot be approved (over the limit).

## Option for the project owner (not implemented)

Whether to expose **pasted text as its own user-facing mode** again is an architectural decision for the
owner. For: people with existing content would have a proper place for it instead of the keyword box, and
it would be grounded in their text. Against: it reopens the three-mode scope decision, and a text mode
needs its own limits and copy. Until decided, the keyword message points to "upload your PDF".
