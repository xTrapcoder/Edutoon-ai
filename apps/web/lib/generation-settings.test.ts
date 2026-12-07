import { describe, expect, it } from 'vitest';
import { formatTargetDuration } from './format';
import {
  DEFAULT_DURATION_MS,
  durationProblem,
  formatClock,
  durationRangeFrom,
  FALLBACK_DURATION_RANGE,
  isValidDurationMs,
  parseClock,
  type DurationRange,
} from './generation-settings';

/** The shipped policy, written out here so these tests do not read it from the code they check. */
const RANGE: DurationRange = { minMs: 60_000, maxMs: 600_000 };

describe('the fallback range (used only until the API has answered)', () => {
  it('is the shipped policy: one minute up to ten, defaulting to five', () => {
    expect(FALLBACK_DURATION_RANGE).toEqual(RANGE);
    expect(DEFAULT_DURATION_MS).toBe(300_000);
  });
});

describe('durationRangeFrom: what the API reports becomes the range', () => {
  it("uses the API's numbers, whatever they are", () => {
    expect(
      durationRangeFrom({ min_target_duration_ms: 60_000, max_target_duration_ms: 300_000 }),
    ).toEqual({ minMs: 60_000, maxMs: 300_000 });
    expect(
      durationRangeFrom({ min_target_duration_ms: 30_000, max_target_duration_ms: 1_800_000 }),
    ).toEqual({ minMs: 30_000, maxMs: 1_800_000 });
  });

  it('falls back when there is no answer, and never builds a range nobody can fill in', () => {
    expect(durationRangeFrom(undefined)).toBe(FALLBACK_DURATION_RANGE);
    for (const [min, max] of [
      [60_000, 59_000], // a maximum below the minimum
      [0, 600_000], // a zero minimum
      [-5, 600_000],
      [60_000.5, 600_000], // not whole milliseconds
      [60_000, Number.NaN],
    ] as const) {
      expect(durationRangeFrom({ min_target_duration_ms: min, max_target_duration_ms: max })).toBe(
        FALLBACK_DURATION_RANGE,
      );
    }
  });

  it('moves every check and message with the range, with no constant to edit', () => {
    const five = durationRangeFrom({
      min_target_duration_ms: 60_000,
      max_target_duration_ms: 300_000,
    });
    expect(isValidDurationMs(300_000, five)).toBe(true);
    expect(isValidDurationMs(301_000, five)).toBe(false);
    expect(durationProblem(301_000, five)).toBe(
      'Videos longer than 5:00 are not supported yet. Enter a length from 1:00 to 5:00.',
    );
    const twenty = durationRangeFrom({
      min_target_duration_ms: 60_000,
      max_target_duration_ms: 1_200_000,
    });
    expect(isValidDurationMs(1_200_000, twenty)).toBe(true);
    expect(durationProblem(1_201_000, twenty)).toMatch(/longer than 20:00 are not supported yet/);
  });
});

describe('formatClock', () => {
  it.each([
    [0, '0:00'],
    [59_999, '0:59'],
    [60_000, '1:00'],
    [225_000, '3:45'],
    [600_000, '10:00'],
    [1_800_000, '30:00'],
    [3_725_000, '1:02:05'],
  ])('writes %i ms as %s', (ms, text) => {
    expect(formatClock(ms)).toBe(text);
  });
});

describe('parseClock', () => {
  it.each([
    ['5', 300_000],
    ['05', 300_000],
    ['5:00', 300_000],
    ['5:30', 330_000],
    ['05:30', 330_000],
    ['10:00', 600_000],
    ['30:00', 1_800_000],
    ['0:59', 59_000],
    [' 7:15 ', 435_000],
    ['12', 720_000],
  ])('reads %j as %i ms', (text, ms) => {
    expect(parseClock(text)).toBe(ms);
  });

  it.each(['', ' ', 'five', '5.5', '5:5', '5:60', '5:99', '-1', '5:30:00', '90s', '5 min', '1000'])(
    'refuses %j rather than guessing',
    (text) => {
      expect(parseClock(text)).toBeNull();
    },
  );
});

describe('isValidDurationMs', () => {
  it('accepts any whole number of seconds from one minute to ten, not just round minutes', () => {
    for (const ms of [60_000, 61_000, 225_000, 331_000, 599_000, 600_000]) {
      expect(isValidDurationMs(ms, RANGE)).toBe(true);
    }
  });

  it('refuses shorter, longer, fractional and non-integer lengths', () => {
    for (const ms of [0, 59_000, 59_999, 600_001, 601_000, 1_800_000, 3_600_000, 90_500, 1.5]) {
      expect(isValidDurationMs(ms, RANGE)).toBe(false);
    }
  });

  it('does not turn into fixed buckets: every second between the limits is accepted', () => {
    let accepted = 0;
    for (let ms = RANGE.minMs; ms <= RANGE.maxMs; ms += 1000) {
      if (isValidDurationMs(ms, RANGE)) accepted += 1;
    }
    expect(accepted).toBe(541);
  });
});

describe('durationProblem', () => {
  it('says nothing about a length that can be chosen', () => {
    expect(durationProblem(300_000, RANGE)).toBeNull();
    expect(durationProblem(225_000, RANGE)).toBeNull();
  });

  it('is honest that longer videos are not supported yet, and gives the range', () => {
    expect(durationProblem(660_000, RANGE)).toBe(
      'Videos longer than 10:00 are not supported yet. Enter a length from 1:00 to 10:00.',
    );
    expect(durationProblem(3_600_000, RANGE)).toMatch(/longer than 10:00 are not supported yet/);
  });

  it('says what to enter when the text was not a length, or was too short', () => {
    expect(durationProblem(null, RANGE)).toBe(
      'Enter a length from 1:00 to 10:00, such as 5 or 7:30.',
    );
    expect(durationProblem(30_000, RANGE)).toMatch(/shorter than 1:00 are not supported/);
  });
});

describe('the supported range is 1:00 to 10:00 and nothing longer can be chosen', () => {
  it.each([601_000, 660_000, 1_800_000, 3_600_000, 3_600_001])(
    'rejects %i ms, and says why',
    (ms) => {
      expect(isValidDurationMs(ms, RANGE)).toBe(false);
      expect(durationProblem(ms, RANGE)).toMatch(/longer than 10:00 are not supported yet/);
    },
  );

  it.each([59_000, 0])('rejects %i ms as too short', (ms) => {
    expect(isValidDurationMs(ms, RANGE)).toBe(false);
    expect(durationProblem(ms, RANGE)).toMatch(/shorter than 1:00/);
  });

  it('accepts exactly the two ends of the range', () => {
    expect(isValidDurationMs(60_000, RANGE)).toBe(true);
    expect(isValidDurationMs(600_000, RANGE)).toBe(true);
    expect(durationProblem(600_000, RANGE)).toBeNull();
  });
});

describe('formatTargetDuration', () => {
  it('writes whole minutes as before and everything else exactly', () => {
    expect(formatTargetDuration(300_000)).toBe('5 minutes');
    expect(formatTargetDuration(60_000)).toBe('1 minute');
    expect(formatTargetDuration(225_000)).toBe('3 min 45 s');
    expect(formatTargetDuration(65_000)).toBe('1 min 05 s');
    expect(formatTargetDuration(45_000)).toBe('45 s');
  });
});
