import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { OFFERED_MODES, INSTRUCTIONS_OFFERED } from '@/lib/scope';
import { renderWithClient } from '@/test/render';
import { CreateProjectWizard } from './create-project-wizard';
import { isModeAvailable, usesInstructions } from './wizard-model';

// No scope mock here: these hold the product as shipped. It offers exactly four ways to make a
// video: PDF -> video, keywords -> video and PDF + keywords -> video (since 2026-10-27), and
// pasted text -> video (again since 2026-11-16).
describe('The offered scope', () => {
  it('is exactly the four modes', () => {
    expect([...OFFERED_MODES].sort()).toEqual(['both', 'keywords', 'pdf', 'text']);
    expect(INSTRUCTIONS_OFFERED).toBe(true);
    for (const mode of ['pdf', 'keywords', 'both', 'text'] as const) {
      expect(isModeAvailable(mode)).toBe(true);
    }
    for (const mode of ['pptx', 'instructions', 'scan'] as const) {
      expect(isModeAvailable(mode)).toBe(false);
    }
    expect(usesInstructions('pdf')).toBe(true);
    expect(usesInstructions('both')).toBe(true);
    expect(usesInstructions('keywords')).toBe(false);
    expect(usesInstructions('text')).toBe(false);
  });

  it('shows four source cards and no other mode', () => {
    renderWithClient(<CreateProjectWizard />);

    const cards = screen.getAllByRole('radio').map((radio) => (radio as HTMLInputElement).value);
    expect(cards).toEqual(['pdf', 'keywords', 'both', 'text']);
    expect(screen.getByRole('radio', { name: /^PDF → Video/ })).toBeEnabled();
    expect(screen.getByRole('radio', { name: /^Keywords → Video/ })).toBeEnabled();
    expect(screen.getByRole('radio', { name: /^PDF \+ Keywords → Video/ })).toBeEnabled();
    expect(screen.queryByRole('radio', { name: /PowerPoint/ })).not.toBeInTheDocument();
    expect(screen.getByRole('radio', { name: /^Paste text → Video/ })).toBeEnabled();
  });

  it('asks for pasted text, and nothing else, when that card is chosen', async () => {
    renderWithClient(<CreateProjectWizard />);

    await userEvent.click(screen.getByRole('radio', { name: /^Paste text → Video/ }));

    expect(screen.getByLabelText(/^Your text/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/^Instructions/)).not.toBeInTheDocument();
    expect(screen.queryByText(/drag and drop your pdf/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/sampled evenly/)).not.toBeInTheDocument();
  });

  it('offers optional instructions with a PDF, none with keywords alone, and labels general knowledge', async () => {
    renderWithClient(<CreateProjectWizard />);

    expect(screen.getByLabelText(/^Instructions/)).toBeInTheDocument();
    expect(screen.getByText(/read by OCR on this machine/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole('radio', { name: /^Keywords → Video/ }));
    expect(screen.queryByLabelText(/^Instructions/)).not.toBeInTheDocument();
    expect(screen.getByRole('note')).toHaveTextContent(/not checked against a source/);
  });
});
