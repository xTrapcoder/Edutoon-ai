import type { ScriptDetail, ScriptSegment, Topic, VerdictStatus } from '@edutoon/contracts';
import { exceedsWordLimit, overWordLimitHeadline } from '@/lib/script-limit';
import type { Tone } from '@/lib/workflow';

export { exceedsWordLimit, overWordLimitHeadline };

export const VERDICT: Record<VerdictStatus, { label: string; tone: Tone }> = {
  supported: { label: 'Supported', tone: 'success' },
  partially_supported: { label: 'Partly supported', tone: 'warning' },
  unsupported: { label: 'Not supported', tone: 'danger' },
  contradicted: { label: 'Contradicted', tone: 'danger' },
  general_knowledge: { label: 'General knowledge, not checked', tone: 'warning' },
};

/** A section's name: the topic it covers, or "Section N" if it is not tied to one. */
export function segmentTitle(segment: ScriptSegment, topics: readonly Topic[]): string {
  const topic = segment.topic_id
    ? topics.find((candidate) => candidate.id === segment.topic_id)
    : undefined;
  return topic?.title ?? `Section ${segment.segment_index + 1}`;
}

/** Narration is stored as plain text; blank lines separate paragraphs. */
export function paragraphs(text: string): string[] {
  return text
    .split(/\n{2,}/)
    .map((paragraph) => paragraph.replace(/\s*\n\s*/g, ' ').trim())
    .filter((paragraph) => paragraph.length > 0);
}

/**
 * How many words `text` has: its runs of non-whitespace characters. The API counts the same way
 * (`edutoon.domain.script_words.count_words`, whose whitespace is exactly this `\s`); the cases
 * both sides must agree on are in `apps/api/tests/data/word_count_cases.json`.
 */
export function wordCount(text: string): number {
  return text.match(/\S+/g)?.length ?? 0;
}

/**
 * The words of a script. The API's figure - counted from the stored text - is used when it gives
 * one; counting the sections shown is the same number by the same method.
 */
export function scriptWordCount(script: ScriptDetail): number {
  return (
    script.word_count ??
    script.segments.reduce((total, segment) => total + wordCount(segment.narration_text), 0)
  );
}

/** The most words a script may hold, as the API states it (`MAX_SCRIPT_WORDS`); null if unstated. */
export function scriptWordLimit(script: Pick<ScriptDetail, 'word_limit'>): number | null {
  return script.word_limit ?? null;
}

/**
 * Whether the script holds more words than its limit. Such a script - a draft written before the
 * limit, say - cannot be approved, narrated, storyboarded or rendered, whatever its status says.
 */
export function isOverWordLimit(script: ScriptDetail): boolean {
  const limit = scriptWordLimit(script);
  return exceedsWordLimit(script) || (limit !== null && scriptWordCount(script) > limit);
}

export interface DurationComparison {
  /** Signed: positive means the script is longer than the target. */
  differenceMs: number;
  /** A gentle description, or null when it is close enough not to mention. */
  note: string | null;
}

/** How the script's estimated length compares with the target the person chose. */
export function compareDuration(
  estimatedMs: number | null,
  targetMs: number,
): DurationComparison | null {
  if (estimatedMs === null || estimatedMs <= 0) return null;
  const differenceMs = estimatedMs - targetMs;
  const ratio = Math.abs(differenceMs) / targetMs;
  if (ratio <= 0.2) return { differenceMs, note: null };
  return {
    differenceMs,
    note: differenceMs < 0 ? 'Shorter than your target' : 'Longer than your target',
  };
}
