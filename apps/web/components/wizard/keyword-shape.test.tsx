import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { renderWithClient } from '@/test/render';
import { CreateProjectWizard } from './create-project-wizard';
import { KeywordInput } from './keyword-input';
import {
  KEYWORD_PHRASE_MESSAGE,
  MAX_KEYWORD_WORDS,
  keywordWordCount,
  mergeKeywords,
  overlongKeywordEntries,
} from './wizard-model';

vi.mock('@/lib/scope', () => ({
  OFFERED_MODES: ['pdf', 'keywords', 'both'],
  INSTRUCTIONS_OFFERED: true,
}));

const PASSAGE = 'The brewing process produces a dark lager known as bock beer'; // 11 words
const SIX = 'one two three four five six';
const SEVEN = 'one two three four five six seven';
const ARTICLE =
  'Data science is an interdisciplinary academic field that uses statistics, scientific ' +
  'computing, scientific methods, processing, scientific visualization, algorithms and systems ' +
  'to extract or extrapolate knowledge and insights from potentially noisy, structured or ' +
  'unstructured data.';

describe('a keyword is a word or a short phrase', () => {
  it('has the limit and the wording the API has', () => {
    expect(MAX_KEYWORD_WORDS).toBe(6);
    expect(KEYWORD_PHRASE_MESSAGE).toBe(
      'EduToon Keywords Only accepts keywords and short phrases, not paragraphs or article passages. If you want to create a lesson from existing content, upload your PDF instead.',
    );
  });

  it('counts words the way the API does', () => {
    expect(keywordWordCount('Photosynthesis')).toBe(1);
    expect(keywordWordCount('  Systematic   investment\tplan ')).toBe(3);
    expect(keywordWordCount(SIX)).toBe(6);
    expect(keywordWordCount(SEVEN)).toBe(7);
  });

  it.each([
    ['a single word', 'Photosynthesis', ['Photosynthesis']],
    ['a three-word phrase', 'Systematic investment plan', ['Systematic investment plan']],
    ['exactly six words', SIX, [SIX]],
  ])('accepts %s', (_name, raw, expected) => {
    const merged = mergeKeywords([], raw);
    expect(merged.keywords).toEqual(expected);
    expect(merged.tooManyWords).toEqual([]);
  });

  it('refuses a seven-word entry whole, never shortening it', () => {
    const merged = mergeKeywords([], SEVEN);
    expect(merged.keywords).toEqual([]);
    expect(merged.tooManyWords).toEqual([SEVEN]);
  });

  it('refuses a sentence and a long article passage', () => {
    expect(mergeKeywords([], PASSAGE).tooManyWords).toEqual([PASSAGE]);
    // One passage with no comma, semicolon or new line is one entry.
    const passage = ARTICLE.split(',').join('');
    const merged = mergeKeywords([], passage);
    expect(merged.keywords).toEqual([]);
    expect(merged.tooManyWords).toEqual([passage]);
  });

  it('accepts several valid keywords separated by commas', () => {
    expect(mergeKeywords([], 'Logic gates, Boolean algebra, Flip-flops').keywords).toEqual([
      'Logic gates',
      'Boolean algebra',
      'Flip-flops',
    ]);
  });

  it('accepts several valid keywords separated by new lines', () => {
    expect(mergeKeywords([], 'Logic gates\nBoolean algebra\r\nFlip-flops\n').keywords).toEqual([
      'Logic gates',
      'Boolean algebra',
      'Flip-flops',
    ]);
  });

  it('judges each entry on its own, not the whole input', () => {
    // Sixteen words in all, but never more than six in one entry.
    const merged = mergeKeywords(
      [],
      `${SIX}, alpha beta gamma delta epsilon zeta; alpha beta gamma delta`,
    );
    expect(merged.keywords).toHaveLength(3);
    expect(merged.tooManyWords).toEqual([]);
  });

  it('adds the valid entries of a mixed list and names only the invalid ones', () => {
    const merged = mergeKeywords([], `Photosynthesis, ${PASSAGE}\nChlorophyll; ${SEVEN}`);
    expect(merged.keywords).toEqual(['Photosynthesis', 'Chlorophyll']);
    expect(merged.tooManyWords).toEqual([PASSAGE, SEVEN]);
    expect(overlongKeywordEntries(`Photosynthesis, ${PASSAGE}`)).toEqual([PASSAGE]);
  });
});

function Harness() {
  const [keywords, setKeywords] = useState<string[]>([]);
  return <KeywordInput keywords={keywords} onChange={setKeywords} />;
}

describe('the keyword box', () => {
  it('shows the message and the entry, and will not add it, for a passage', async () => {
    renderWithClient(<Harness />);

    await userEvent.click(screen.getByLabelText('Add a keyword'));
    await userEvent.paste(PASSAGE);

    const alert = await screen.findByTestId('keyword-phrase-error');
    expect(alert).toHaveTextContent(KEYWORD_PHRASE_MESSAGE);
    expect(alert).toHaveTextContent(PASSAGE);
    expect(alert).toHaveTextContent('(11 words)');
    expect(screen.getByRole('button', { name: 'Add keyword' })).toBeDisabled();
    expect(screen.getByLabelText('Add a keyword')).toHaveAttribute('aria-invalid', 'true');
  });

  it('adds the good keywords of a paste and keeps the bad entry in the box to correct', async () => {
    renderWithClient(<Harness />);

    const box = screen.getByLabelText('Add a keyword');
    await userEvent.click(box);
    await userEvent.paste(`Photosynthesis, ${SEVEN}, Chlorophyll`);

    const added = screen.getByRole('list', { name: 'Keywords added' });
    expect(added).toHaveTextContent('Photosynthesis');
    expect(added).toHaveTextContent('Chlorophyll');
    expect(box).toHaveValue(SEVEN); // not dropped, not shortened
    expect(await screen.findByTestId('keyword-phrase-error')).toHaveTextContent(SEVEN);
  });

  it('adds nothing and shows the message when a whole article is pasted', async () => {
    renderWithClient(<Harness />);

    const box = screen.getByLabelText('Add a keyword');
    await userEvent.click(box);
    // Pasted with commas, as a pasted article is: every piece is a fragment of a sentence.
    await userEvent.paste(ARTICLE.split(' and ').join(' and, '));

    const alert = await screen.findByTestId('keyword-phrase-error');
    expect(alert).toHaveTextContent(KEYWORD_PHRASE_MESSAGE);
  });

  it('is happy with a six-word phrase', async () => {
    renderWithClient(<Harness />);

    await userEvent.type(screen.getByLabelText('Add a keyword'), `${SIX}{Enter}`);

    expect(screen.queryByTestId('keyword-phrase-error')).not.toBeInTheDocument();
    expect(screen.getByRole('list', { name: 'Keywords added' })).toHaveTextContent(SIX);
  });
});

describe('the wizard', () => {
  it('does not move on while the keyword box holds a passage, and does not drop it silently', async () => {
    renderWithClient(<CreateProjectWizard />);

    await userEvent.type(screen.getByLabelText(/project title/i), 'Data Science');
    await userEvent.click(screen.getByRole('radio', { name: /^Keywords/ }));
    await userEvent.click(screen.getByLabelText('Add a keyword'));
    await userEvent.paste(PASSAGE);
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));

    // Still on the first step, with the entry named.
    expect(screen.getByLabelText(/project title/i)).toBeInTheDocument();
    expect(await screen.findByTestId('keyword-phrase-error')).toHaveTextContent(PASSAGE);
  });
});
