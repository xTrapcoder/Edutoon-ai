import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { scriptDetail } from '@/test/fixtures';
import {
  exceedsWordLimit,
  isOverWordLimit,
  overWordLimitHeadline,
  scriptWordCount,
  scriptWordLimit,
  wordCount,
} from './script-model';

// The cases the API's own counter (`edutoon.domain.script_words.count_words`) is tested against:
// one method on both sides, so a script's words are the same number in the database and on screen.
const SHARED_CASES: { text: string; words: number; why: string }[] = JSON.parse(
  readFileSync(resolve(__dirname, '../../../api/tests/data/word_count_cases.json'), 'utf-8'),
);

describe('wordCount', () => {
  it('agrees with the API on every shared case', () => {
    expect(SHARED_CASES.length).toBeGreaterThanOrEqual(10);
    for (const { text, words, why } of SHARED_CASES) {
      expect(wordCount(text), why).toBe(words);
    }
  });
});

describe("a script's word count", () => {
  const segment = (text: string, index: number) => ({
    ...scriptDetail().segments[0]!,
    id: `00000000-0000-4000-8000-00000000000${index}`,
    segment_index: index,
    narration_text: text,
  });

  it("is the API's figure when it gives one", () => {
    const detail = scriptDetail({
      segments: [segment('one two three', 0)],
      word_count: 3,
      word_limit: 500,
    });
    expect(scriptWordCount(detail)).toBe(3);
    expect(scriptWordLimit(detail)).toBe(500);
  });

  it('is counted from the sections shown, the same way, when the API gives none', () => {
    const detail = scriptDetail({
      segments: [segment('one two three', 0), segment('four  five\nsix seven', 1)],
    });
    expect(scriptWordCount(detail)).toBe(7);
    expect(scriptWordLimit(detail)).toBeNull();
    expect(isOverWordLimit(detail)).toBe(false); // no limit stated: never "over"
  });

  it('is over the limit only when it has more words than the limit', () => {
    const at = scriptDetail({ word_count: 500, word_limit: 500 });
    const over = scriptDetail({ word_count: 501, word_limit: 500 });
    expect(isOverWordLimit(at)).toBe(false);
    expect(isOverWordLimit(over)).toBe(true);
  });

  it('never treats a PDF script (no word limit) as over, whatever its length', () => {
    for (const words of [522, 800, 1500]) {
      const pdf = scriptDetail({ word_count: words, word_limit: null, over_word_limit: null });
      expect(scriptWordLimit(pdf)).toBeNull();
      expect(exceedsWordLimit(pdf)).toBe(false);
      expect(isOverWordLimit(pdf)).toBe(false);
    }
    // Keywords Mode: 500 is allowed, 501 is not.
    expect(isOverWordLimit(scriptDetail({ word_count: 500, word_limit: 500 }))).toBe(false);
    expect(isOverWordLimit(scriptDetail({ word_count: 501, word_limit: 500 }))).toBe(true);
  });

  it("believes the API's verdict on the stored text over any figure", () => {
    expect(exceedsWordLimit({ over_word_limit: true, word_count: null, word_limit: null })).toBe(
      true,
    );
    expect(exceedsWordLimit({ over_word_limit: false, word_count: 900, word_limit: 500 })).toBe(
      false,
    );
    expect(exceedsWordLimit({ word_count: 937, word_limit: 500 })).toBe(true);
    expect(exceedsWordLimit({ word_count: null, word_limit: 500 })).toBe(false); // nothing is guessed
    expect(isOverWordLimit(scriptDetail({ over_word_limit: true }))).toBe(true);
  });

  it('says what the API says when a script is over', () => {
    expect(overWordLimitHeadline(500)).toBe('Over the 500-word limit — regeneration required');
    expect(overWordLimitHeadline(null)).toBe('Over the word limit — regeneration required');
  });
});
