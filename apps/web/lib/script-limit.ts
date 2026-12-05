import type { Project, Script } from '@edutoon/contracts';

/**
 * The word limit belongs to Keywords Mode only (`source_type: 'topic'`). A PDF project - PDF, PDF +
 * keywords, scanned PDF - has no word limit; it is bounded by its page and size limits, the claim
 * checks and the video-length ceiling. The API says so itself (`word_limit: null`); this is the
 * same rule applied again on the client, from the project's own mode, so a response written
 * before the rule changed (or by a server that has not restarted) can never put a false
 * "over the word limit" on a PDF project.
 */
export const WORD_LIMITED_SOURCE_TYPE = 'topic';

export function wordLimitApplies(project: Pick<Project, 'source_type'>): boolean {
  return project.source_type === WORD_LIMITED_SOURCE_TYPE;
}

interface WordLimitFields {
  word_limit?: number | null;
  over_word_limit?: boolean | null;
  word_limit_message?: string | null;
}

/** `script` as it applies to `project`: for a project with no word limit, no limit and no verdict. */
export function forProject<T extends WordLimitFields>(
  script: T,
  project: Pick<Project, 'source_type'>,
): T {
  if (wordLimitApplies(project)) return script;
  return { ...script, word_limit: null, over_word_limit: false, word_limit_message: null };
}

/**
 * What the owner is told about a stored script that is over its word limit - the API's own sentence
 * (`edutoon.domain.script_words.OVER_LIMIT_HEADLINE`), so the two never differ.
 */
export function overWordLimitHeadline(limit: number | null): string {
  return limit === null
    ? 'Over the word limit — regeneration required'
    : `Over the ${limit}-word limit — regeneration required`;
}

/**
 * Whether a script as the API describes it (list or detail) is over its word limit. The API's
 * verdict on the stored text (`over_word_limit`) is used; a response without one is judged from the
 * count and limit it gives. Nothing is guessed when neither is there.
 */
export function exceedsWordLimit(
  script: Pick<Script, 'over_word_limit' | 'word_count' | 'word_limit'>,
  project?: Pick<Project, 'source_type'>,
): boolean {
  if (project && !wordLimitApplies(project)) return false;
  if (script.over_word_limit != null) return script.over_word_limit;
  return (
    script.word_count != null && script.word_limit != null && script.word_count > script.word_limit
  );
}
