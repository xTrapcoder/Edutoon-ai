import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { renderWithClient } from '@/test/render';
import { CreateProjectWizard } from './create-project-wizard';
import { KeywordInput } from './keyword-input';
import {
  BULK_KEYWORD_THRESHOLD,
  BULK_KEYWORDS_MESSAGE,
  MAX_KEYWORDS,
  mergeKeywords,
  needsBulkConfirmation,
} from './wizard-model';

vi.mock('@/lib/scope', () => ({
  OFFERED_MODES: ['pdf', 'keywords', 'both'],
  INSTRUCTIONS_OFFERED: true,
}));

const list = (count: number, separator = ', ') =>
  Array.from({ length: count }, (_, i) => `term ${i}`).join(separator);

function Harness() {
  const [keywords, setKeywords] = useState<string[]>([]);
  return <KeywordInput keywords={keywords} onChange={setKeywords} />;
}

const paste = async (text: string) => {
  await userEvent.click(screen.getByLabelText('Add a keyword'));
  await userEvent.paste(text);
};
const added = () => screen.queryByRole('list', { name: 'Keywords added' });

describe('the high-volume paste confirmation', () => {
  it("asks from 50 keywords in one action, with the owner's wording; the cap stays 500", () => {
    expect(BULK_KEYWORD_THRESHOLD).toBe(50);
    expect(MAX_KEYWORDS).toBe(500);
    expect(BULK_KEYWORDS_MESSAGE).toBe(
      "You've added a large number of keywords at once. If you pasted an article or document, EduToon reads documents through PDF upload. Keywords Only is designed for individual terms and short phrases. Would you like to continue?",
    );
    expect(needsBulkConfirmation(list(49))).toBe(false);
    expect(needsBulkConfirmation(list(50))).toBe(true);
    expect(needsBulkConfirmation(list(60, '\n'))).toBe(true);
  });

  it('adds 49 keywords at once without asking', async () => {
    renderWithClient(<Harness />);
    await paste(list(49));

    expect(screen.queryByTestId('bulk-keyword-confirmation')).not.toBeInTheDocument();
    expect(within(added()!).getAllByRole('listitem')).toHaveLength(49);
  });

  it('holds 50 keywords, shows the message, and adds nothing until confirmed', async () => {
    renderWithClient(<Harness />);
    await paste(list(50));

    const box = await screen.findByTestId('bulk-keyword-confirmation');
    expect(box).toHaveTextContent(BULK_KEYWORDS_MESSAGE);
    expect(box).toHaveTextContent('50 keywords are waiting');
    expect(added()).not.toBeInTheDocument();
    expect(screen.getByLabelText('Add a keyword')).toBeDisabled();
  });

  it('adds them all on Continue, when separated by new lines too', async () => {
    renderWithClient(<Harness />);
    await paste(list(75, '\n'));
    await userEvent.click(await screen.findByRole('button', { name: 'Continue' }));

    expect(within(added()!).getAllByRole('listitem')).toHaveLength(75);
    expect(screen.queryByTestId('bulk-keyword-confirmation')).not.toBeInTheDocument();
    expect(screen.getByLabelText('Add a keyword')).toBeEnabled();
  });

  it('adds nothing on Cancel and leaves the box usable', async () => {
    renderWithClient(<Harness />);
    await paste(list(50));
    await userEvent.click(await screen.findByRole('button', { name: 'Cancel' }));

    expect(screen.queryByTestId('bulk-keyword-confirmation')).not.toBeInTheDocument();
    expect(added()).not.toBeInTheDocument();
    expect(screen.getByLabelText('Add a keyword')).toBeEnabled();
    expect(screen.getByLabelText('Add a keyword')).toHaveValue('');
  });

  it('is a confirmation, not a cap: 500 can be added, and the 501st is still refused', async () => {
    renderWithClient(<Harness />);
    await paste(list(501));
    await userEvent.click(await screen.findByRole('button', { name: 'Continue' }));

    expect(within(added()!).getAllByRole('listitem')).toHaveLength(500);
    expect(screen.getByRole('status')).toHaveTextContent('1 over the limit of 500');
    expect(mergeKeywords([], list(500)).keywords).toHaveLength(500);
  });

  it('still keeps an over-long entry in the box to correct after confirming', async () => {
    renderWithClient(<Harness />);
    await paste(`${list(50)}, one two three four five six seven`);
    await userEvent.click(await screen.findByRole('button', { name: 'Continue' }));

    expect(within(added()!).getAllByRole('listitem')).toHaveLength(50);
    expect(screen.getByLabelText('Add a keyword')).toHaveValue('one two three four five six seven');
    expect(screen.getByTestId('keyword-phrase-error')).toBeInTheDocument();
  });
});

describe('the wizard', () => {
  it('does not move on while a large paste is waiting for confirmation', async () => {
    renderWithClient(<CreateProjectWizard />);
    await userEvent.type(screen.getByLabelText(/project title/i), 'Data Science');
    await userEvent.click(screen.getByRole('radio', { name: /^Keywords/ }));
    await paste(list(60));
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));

    expect(screen.getByLabelText(/project title/i)).toBeInTheDocument(); // still on step 1
    expect(screen.getByTestId('bulk-keyword-confirmation')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Continue' }));
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    expect(screen.queryByLabelText(/project title/i)).not.toBeInTheDocument(); // on to step 2
  });
});
