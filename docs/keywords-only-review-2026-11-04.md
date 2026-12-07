# Keywords-only topic review - investigation and fix (2026-11-04)

Project examined: "Data Science" (`01a1a200-9574-725a-b28f-d6843c7180a0`, `source_type: topic`, 200 keywords,
8 minutes, English (India)). Nothing in it was changed.

## What the database showed

| Fact | Evidence |
| --- | --- |
| All 200 topics are `origin=user`, `status=accepted`, created in the same instant as the project | `project_topics`, `created_at` identical |
| Claims were enqueued 20 s after the keywords were added, with no decision in between | `audit_logs`: `topics.keywords_added` 15:21:49, `claims.extraction_enqueued` 15:22:10 |
| The decision buttons *do* save | `audit_logs`: two `topics.updated` entries on one topic, accepted -> rejected -> accepted, 15:22:26-27 |
| 1,523 `general_knowledge` claims exist, all tied to a topic | `claim_verifications` |

## Root causes

1. **Automatic acceptance.** `services/project_topics.add_keyword_topics` stored every keyword `accepted` ("the
   user chose them"), a documented rule written when keywords only steered a PDF. In a keywords-only project the
   keywords are the whole lesson, so the review step was skipped by construction.
2. **Buttons "stuck on Accept".** There was no defect in the request path (`PATCH` -> database -> response ->
   cache; the audit trail above proves it). The topics were already accepted, so Accept looked selected and
   pressing it changed nothing. `useUpdateTopic` also redrew from the request, not the saved response.
3. **Inconsistent progress.** Two independent rules disagreed. `lib/pipeline.ts` `topicsOutcome` only believed in
   topics from an extraction job, so a keywords project read "Pending - Ready to extract" forever; `claimsOutcome`
   marked Claims "Completed" from the claims alone; and `lib/workflow.ts` treated "a claim run succeeded" as proof
   the topics were settled. No stage was reading the topic decisions.
4. **No mandatory review.** Nothing server-side stopped claims or a script starting while topics were undecided.

## The fix

Backend (no migration; `proposed` is the stored "Needs review"):

- Keywords of a keywords-only project start `proposed`; a PDF project's keywords still start `accepted`.
- `POST /v1/projects/{id}/topics/decisions` - one decision for many topics, all-or-nothing, project-scoped (a
  foreign or unknown id is a 404 and changes nothing), idempotent, audited (`topics.decided`).
- `enqueue_claim_extraction` and `enqueue_script_generation` refuse (400) while any keyword is undecided
  (`domain.topic_tree.topics_needing_review`). Accepted-only selection, skip-if-already-extracted and the
  late-rejection behaviour were already correct and are now pinned by tests.

Web:

- Topics stage = the owner's decisions (pending until every keyword is decided and one accepted); Claims is
  `blocked` until then; new workflow stage `topics_review` ("Topics need review").
- Topics page: Total / Accepted / Needs review / Rejected tiles, a "Review every topic" banner, a bulk bar
  (accept, reject, or send back to review - each asks first), Proceed and "Extract & verify claims" disabled with
  the reason until the review is complete. The saved topic (single) or topics (bulk) from the API redraw the list.

Existing projects: nothing was rewritten. "Data Science" keeps its 200 accepted topics; its owner can reset them
with "Send all decided topics back to review (200)" and decide again.

## Verification

- API: `tests/test_keywords_only_topic_review.py` - 25 tests (initial state, accept / needs review / reject,
  change later, reload, counts, project scoping, 404 not 403, bulk, malformed bodies, idempotency key, the gate,
  accepted-only and no duplicate claims, end to end through the API). Related suites run alongside it: 455 passed;
  `test_topics_api` / `test_services_project_topics` / route-policy / idempotency-contract: 226 passed.
- Web: `components/topics/keywords-review.test.tsx` (11), new cases in `lib/pipeline.test.ts` and
  `lib/workflow.test.ts`; `tsc` and ESLint clean.
- Live (QA stack on :8001/:3001 with its own database, stopped afterwards): six keywords arrived as Needs review;
  Accept saved, survived a reload and was in the database; bulk accept (confirmed) opened the gate; with one
  topic sent back to review the API answered 400 to claims, and 202 once it was decided.

## Not done / not verified

- The running app on :3000/:8000 still holds the old API code (a script job is running on this project, so the
  worker was deliberately not restarted). Restart `make dev` / the API when no job is running to pick this up.
- The bulk bar acts on the whole project, not on a filtered view; there is no search or filter on the topic list.
- Nobody has used the new page with a real 200-keyword list.
