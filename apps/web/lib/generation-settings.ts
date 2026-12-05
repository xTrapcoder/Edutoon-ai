import type { Language, Orientation } from '@edutoon/contracts';

/**
 * The choices offered for a project's generation settings. The values are the API's own
 * (`Orientation`, `Language`); the limits mirror `edutoon.domain.generation_settings` and are
 * enforced by the API too, so a disagreement surfaces as a clear error, never a bad save.
 *
 * **Duration.** A target is any number of whole seconds from one minute up to the longest video
 * that can be rendered today - never a list of preset lengths. The API stores milliseconds and can
 * hold anything from one to sixty minutes; what is *offered* is capped lower, because a longer
 * video is not made (`MAX_RENDER_DURATION_MS` in the API, 10 minutes since 2026-10-27, is the
 * product's maximum and is enforced again on the finished file). **The web app does not keep its
 * own copy of that number**: it asks the API (`GET /v1/limits`, `useDurationRange`) and builds the
 * length control, the messages and the checks from the answer, so changing the API's setting
 * changes the form. `FALLBACK_DURATION_RANGE` is used only while the answer is not there (or
 * cannot be read); the API enforces its own limit either way. A project saved with a longer
 * target before 2026-10-27 keeps it - nothing is changed behind the owner's back - and its
 * workspace offers to set it to the maximum (`TargetOverLimitNotice`).
 */

export const MS_PER_SECOND = 1000;
export const MS_PER_MINUTE = 60_000;

/** The shortest and longest target a person can choose, in milliseconds. */
export interface DurationRange {
  readonly minMs: number;
  readonly maxMs: number;
}

/**
 * The range assumed **only** while the API's own answer (`GET /v1/limits`) is not available: still
 * loading, or it could not be read. It is the shipped policy (1:00 to 10:00), so a form that cannot
 * reach the limits still behaves as the product does; the API enforces its real limit regardless
 * and says so clearly if a chosen length is over it. This is the one place the number appears in
 * the web app.
 */
export const FALLBACK_DURATION_RANGE: DurationRange = {
  minMs: 1 * MS_PER_MINUTE,
  maxMs: 10 * MS_PER_MINUTE,
};

/**
 * The range the API reported, or the fallback when there is no answer or it makes no sense (not
 * whole numbers, not positive, or a maximum below the minimum): a bad answer must never produce a
 * form nobody can fill in.
 */
export function durationRangeFrom(
  limits: { min_target_duration_ms: number; max_target_duration_ms: number } | undefined,
): DurationRange {
  if (!limits) return FALLBACK_DURATION_RANGE;
  const minMs = limits.min_target_duration_ms;
  const maxMs = limits.max_target_duration_ms;
  const sane =
    Number.isInteger(minMs) && Number.isInteger(maxMs) && minMs >= MS_PER_SECOND && maxMs >= minMs;
  return sane ? { minMs, maxMs } : FALLBACK_DURATION_RANGE;
}

export const DEFAULT_DURATION_MS = 5 * MS_PER_MINUTE;

export const DEFAULT_LANGUAGE: Language = 'en-IN';
export const DEFAULT_ORIENTATION: Orientation = 'horizontal';

export interface OrientationOption {
  value: Orientation;
  label: string;
  ratio: string;
  hint: string;
}

export const ORIENTATION_OPTIONS: readonly OrientationOption[] = [
  {
    value: 'horizontal',
    label: 'Horizontal',
    ratio: '16:9',
    hint: 'Best for YouTube and presentations',
  },
  {
    value: 'vertical',
    label: 'Vertical',
    ratio: '9:16',
    hint: 'Best for mobile and short-form content',
  },
];

export interface LanguageOption {
  value: Language;
  label: string;
  hint: string;
}

export const LANGUAGE_OPTIONS: readonly LanguageOption[] = [
  { value: 'en-IN', label: 'English (India)', hint: 'Recommended for Indian students' },
  { value: 'en-GB', label: 'English (UK)', hint: 'British English' },
];

export const orientationLabel = (value: Orientation): string =>
  ORIENTATION_OPTIONS.find((option) => option.value === value)?.label ?? value;

export const languageLabel = (value: Language): string =>
  LANGUAGE_OPTIONS.find((option) => option.value === value)?.label ?? value;

/** `m:ss` (or `h:mm:ss` from an hour): 225_000 is "3:45". Rounded down to whole seconds. */
export function formatClock(ms: number): string {
  const totalSeconds = Math.max(0, Math.floor(ms / MS_PER_SECOND));
  const hours = Math.floor(totalSeconds / 3600);
  const minutes = Math.floor((totalSeconds % 3600) / 60);
  const seconds = totalSeconds % 60;
  const pad = (value: number) => String(value).padStart(2, '0');
  return hours > 0 ? `${hours}:${pad(minutes)}:${pad(seconds)}` : `${minutes}:${pad(seconds)}`;
}

/**
 * A length as a person types it, in milliseconds - or `null` if it is not one. `5` is five
 * minutes; `5:30` and `05:30` are five and a half; seconds must be two digits below 60. Anything
 * else ("5.5", "90s", "five") is `null`: the box says what it accepts instead of guessing.
 */
export function parseClock(text: string): number | null {
  const match = /^(\d{1,3})(?::([0-5]\d))?$/.exec(text.trim());
  if (!match) return null;
  const minutes = Number(match[1]);
  const seconds = match[2] === undefined ? 0 : Number(match[2]);
  return minutes * MS_PER_MINUTE + seconds * MS_PER_SECOND;
}

/** Whether `ms` can be chosen: whole seconds, within `range` (what the API says is supported). */
export function isValidDurationMs(ms: number, range: DurationRange): boolean {
  return Number.isInteger(ms) && ms % MS_PER_SECOND === 0 && ms >= range.minMs && ms <= range.maxMs;
}

/** Why `ms` cannot be chosen, in words for the person - or `null` if it can. */
export function durationProblem(ms: number | null, limits: DurationRange): string | null {
  const range = `${formatClock(limits.minMs)} to ${formatClock(limits.maxMs)}`;
  if (ms === null) return `Enter a length from ${range}, such as 5 or 7:30.`;
  if (ms > limits.maxMs) {
    return `Videos longer than ${formatClock(limits.maxMs)} are not supported yet. Enter a length from ${range}.`;
  }
  if (ms < limits.minMs)
    return `Videos shorter than ${formatClock(limits.minMs)} are not supported. Enter a length from ${range}.`;
  return null;
}
