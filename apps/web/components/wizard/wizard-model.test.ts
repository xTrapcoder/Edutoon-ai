import { describe, expect, it, vi } from 'vitest';
import {
  fileKindOf,
  fileProblem,
  instructionsProblem,
  isModeAvailable,
  MODE_UNAVAILABLE_MESSAGE,
  MAX_INSTRUCTIONS_CHARS,
  MAX_KEYWORDS,
  MAX_PDF_PAGES,
  MAX_TEXT_CHARS,
  MAX_UPLOAD_BYTES,
  MAX_UPLOAD_MB,
  mergeKeywords,
  pageProblem,
  pdfPageCount,
  readPdfPageCount,
  MIN_TEXT_CHARS,
  projectSourceType,
  settingsErrors,
  sourceErrors,
  suggestTitle,
  textProblem,
  usesDeck,
  usesFile,
  usesGeneralKnowledge,
  usesInstructions,
  usesOcr,
  usesKeywords,
  usesText,
  type WizardValues,
} from './wizard-model';

vi.mock('@/lib/scope', () => ({
  // These tests exercise the dormant PowerPoint mode too, so it is offered here as well;
  // scope.test.tsx holds the real defaults (the four modes).
  OFFERED_MODES: ['pdf', 'keywords', 'both', 'pptx', 'text'],
  INSTRUCTIONS_OFFERED: true,
}));

const pdf = (name = 'notes.pdf', size = 1000, type = 'application/pdf') =>
  new File([new Uint8Array(size)], name, { type });

const values = (over: Partial<WizardValues> = {}): WizardValues => ({
  title: 'Networks',
  mode: 'pdf',
  file: pdf(),
  keywords: [],
  text: '',
  instructions: '',
  orientation: 'horizontal',
  durationMs: 300_000,
  language: 'en-IN',
  ...over,
});

describe('mergeKeywords', () => {
  it('splits pasted lists and keeps them in order', () => {
    expect(mergeKeywords([], 'Logic gates, Boolean algebra;\nFlip-flops').keywords).toEqual([
      'Logic gates',
      'Boolean algebra',
      'Flip-flops',
    ]);
  });

  it('refuses a duplicate whatever its case, and says how many', () => {
    const merged = mergeKeywords(['Logic gates'], 'logic GATES, Latches');
    expect(merged.keywords).toEqual(['Logic gates', 'Latches']);
    expect(merged.duplicates).toBe(1);
  });

  it('stops at the limit and reports the surplus', () => {
    const full = Array.from({ length: MAX_KEYWORDS }, (_, i) => `topic ${i}`);
    const merged = mergeKeywords(full, 'one more');
    expect(merged.keywords).toHaveLength(MAX_KEYWORDS);
    expect(merged.overLimit).toBe(1);
  });

  describe('the limit of 500', () => {
    const list = (count: number, separator = ', ') =>
      Array.from({ length: count }, (_, i) => `topic ${i}`).join(separator);

    it('is 500, matching MAX_USER_KEYWORDS in the API', () => {
      expect(MAX_KEYWORDS).toBe(500);
    });

    it.each([0, 1, 200, 201, 500])('accepts %i keywords in one go', (count) => {
      const merged = mergeKeywords([], list(count));
      expect(merged.keywords).toHaveLength(count);
      expect(merged.overLimit).toBe(0);
    });

    it('refuses the 501st and says how many were over', () => {
      const merged = mergeKeywords([], list(501));
      expect(merged.keywords).toHaveLength(500);
      expect(merged.overLimit).toBe(1);
    });

    it('counts keywords, not words, and ignores extra spaces, newlines and empty items', () => {
      const merged = mergeKeywords([], '  alpha   beta ,\n\n gamma;;  ,delta\r\n');
      expect(merged.keywords).toEqual(['alpha beta', 'gamma', 'delta']);
    });

    it('keeps special characters and collapses duplicates before counting', () => {
      const merged = mergeKeywords([], 'C++ & C#, Q&A (2024), c++ & c#');
      expect(merged.keywords).toEqual(['C++ & C#', 'Q&A (2024)']);
      expect(merged.duplicates).toBe(1);
    });
  });
});

describe('fileProblem', () => {
  it('accepts a PDF', () => {
    expect(fileProblem(pdf())).toBeNull();
  });

  it('refuses other files, empty files and huge files, in plain words', () => {
    expect(fileProblem(pdf('notes.docx', 10, 'application/msword'))).toMatch(/not a PDF/);
    expect(fileProblem(pdf('empty.pdf', 0))).toMatch(/empty/);
    const huge = { name: 'big.pdf', type: 'application/pdf', size: 51 * 1024 * 1024 } as File;
    expect(fileProblem(huge)).toMatch(/over 50 MB/);
  });
});

describe('sourceErrors', () => {
  it('asks for what the chosen source needs, and only that', () => {
    expect(sourceErrors(values({ title: ' ', file: null }))).toEqual({
      title: 'Give your project a name.',
      file: 'Choose a PDF to upload.',
    });
    expect(sourceErrors(values({ mode: 'both', file: null, keywords: [] }))).toEqual({
      file: 'Choose a PDF to upload.',
      keywords: 'Add at least one keyword.',
    });
    expect(sourceErrors(values({ mode: 'both', keywords: ['a'] }))).toEqual({});
  });
});

describe('the three modes', () => {
  it('are PDF, keywords and PDF + keywords, each asking only for what it needs', () => {
    for (const mode of ['pdf', 'keywords', 'both', 'pptx'] as const) {
      expect(isModeAvailable(mode)).toBe(true);
    }
    expect(sourceErrors(values({ mode: 'pdf', file: null }))).toEqual({
      file: 'Choose a PDF to upload.',
    });
    expect(sourceErrors(values({ mode: 'keywords', file: null, keywords: [] }))).toEqual({
      keywords: 'Add the topics you want explained.',
    });
    expect(sourceErrors(values({ mode: 'keywords', file: null, keywords: ['NAV'] }))).toEqual({});
  });

  it('send both PDF modes as PDF projects and keywords alone as a topic project', () => {
    for (const mode of ['pdf', 'both'] as const) {
      expect(projectSourceType(mode)).toBe('pdf');
      expect(usesFile(mode)).toBe(true);
    }
    expect(projectSourceType('keywords')).toBe('topic');
    expect(usesFile('keywords')).toBe(false);
    expect(usesGeneralKnowledge('keywords')).toBe(true);
    expect(usesGeneralKnowledge('pdf')).toBe(false);
    expect(usesGeneralKnowledge('both')).toBe(false);
  });

  it('read scanned pages by OCR inside the PDF modes, with no mode of their own', () => {
    expect(usesOcr('pdf')).toBe(true);
    expect(usesOcr('both')).toBe(true);
    expect(usesOcr('keywords')).toBe(false);
    expect(isModeAvailable('scan')).toBe(false);
    expect(isModeAvailable('instructions')).toBe(false);
    expect(MODE_UNAVAILABLE_MESSAGE).toContain('not offered');
  });
});

describe('instructions', () => {
  it('are an optional field of the PDF modes only', () => {
    expect(sourceErrors(values({ instructions: '' }))).toEqual({});
    expect(sourceErrors(values({ instructions: 'Make it suitable for a beginner.' }))).toEqual({});
    for (const mode of ['pdf', 'both'] as const) expect(usesInstructions(mode)).toBe(true);
    for (const mode of ['keywords', 'pptx', 'text'] as const) {
      expect(usesInstructions(mode)).toBe(false);
    }
    expect(
      sourceErrors(values({ mode: 'pptx', instructions: 'x'.repeat(5000), file: pdf('d.pptx') }))
        .instructions,
    ).toBeUndefined();
  });

  it('are refused over the limit, with the limit in the message, counting collapsed spaces', () => {
    expect(instructionsProblem('x'.repeat(MAX_INSTRUCTIONS_CHARS))).toBeNull();
    expect(instructionsProblem('   a   b   ')).toBeNull();
    const problem = instructionsProblem('x'.repeat(MAX_INSTRUCTIONS_CHARS + 1));
    expect(problem).toContain('2,000');
    expect(
      sourceErrors(values({ mode: 'pdf', instructions: 'x'.repeat(2500) })).instructions,
    ).toContain('2,000');
  });
});

/** The shipped policy, written out here rather than read from the code under test. */
const RANGE = { minMs: 60_000, maxMs: 600_000 };

describe('settingsErrors', () => {
  it('accepts any whole number of seconds from 1:00 to 10:00', () => {
    for (const durationMs of [60_000, 61_000, 225_000, 331_000, 600_000]) {
      expect(settingsErrors(values({ durationMs }), RANGE)).toEqual({});
    }
  });

  it('refuses a length that is too short, or longer than can be made yet, and says which', () => {
    expect(settingsErrors(values({ durationMs: 59_000 }), RANGE).duration).toMatch(
      /shorter than 1:00/,
    );
    expect(settingsErrors(values({ durationMs: 2_400_000 }), RANGE).duration).toMatch(
      /longer than 10:00 are not supported yet/,
    );
  });
});

describe('PowerPoint decks', () => {
  const deck = (name = 'induction.pptx', size = 10, type = '') =>
    new File([new Uint8Array(size)], name, { type });

  it('accepts a .pptx by its name or its type, and refuses everything else with the reason', () => {
    expect(fileProblem(deck(), 'pptx')).toBeNull();
    expect(
      fileProblem(
        deck('x', 10, 'application/vnd.openxmlformats-officedocument.presentationml.presentation'),
        'pptx',
      ),
    ).toBeNull();
    expect(fileProblem(deck('notes.docx'), 'pptx')).toMatch(/not a PowerPoint deck/);
    expect(fileProblem(deck('old.ppt'), 'pptx')).toMatch(/Older \.ppt files are not supported/);
    expect(fileProblem(deck('empty.pptx', 0), 'pptx')).toMatch(/empty/);
    expect(fileProblem(deck('induction.pptx'))).toMatch(/not a PDF/); // a PDF is still the default
  });

  it('is a project source of its own, and a file project, but has no keywords', () => {
    expect(projectSourceType('pptx')).toBe('pptx');
    expect(usesFile('pptx')).toBe(true);
    expect(usesDeck('pptx')).toBe(true);
    expect(usesKeywords('pptx')).toBe(false);
    expect(fileKindOf('pptx')).toBe('pptx');
    expect(fileKindOf('both')).toBe('pdf');
  });

  it('names a project from the deck file, dropping .pptx', () => {
    expect(suggestTitle('data_structures-notes.pptx')).toBe('Data structures notes');
  });

  it('asks for a deck, not a PDF, when none is chosen', () => {
    const errors = sourceErrors({ ...values(), mode: 'pptx', file: null });
    expect(errors.file).toBe('Choose a PowerPoint deck to upload.');
  });
});

describe('pasted text (offered again since 2026-11-16)', () => {
  const enough = 'Plants make food from light. '.repeat(20);

  it('is a project source of its own, with no file and no keywords', () => {
    expect(projectSourceType('text')).toBe('text');
    expect(usesText('text')).toBe(true);
    expect(usesFile('text')).toBe(false);
    expect(usesKeywords('text')).toBe(false);
    expect(isModeAvailable('text')).toBe(true);
    // It asks for nothing but the text: no file, no keywords.
    expect(sourceErrors(values({ mode: 'text', file: null, text: enough }))).toEqual({});
    expect(sourceErrors(values({ mode: 'text', file: null, text: '' })).text).toMatch(/paste/i);
  });

  it("asks for text, and says how much is needed, using the API's own limits", () => {
    expect([MIN_TEXT_CHARS, MAX_TEXT_CHARS]).toEqual([300, 200_000]);
    expect(textProblem('   ')).toMatch(/paste the material/i);
    expect(textProblem('x'.repeat(MIN_TEXT_CHARS - 1))).toMatch(/at least 300 characters.*299/);
    expect(textProblem('x'.repeat(MIN_TEXT_CHARS))).toBeNull();
    expect(textProblem('x'.repeat(MAX_TEXT_CHARS))).toBeNull();
    expect(textProblem('x'.repeat(MAX_TEXT_CHARS + 1))).toMatch(/limit is 200,000/);
  });

  it('counts the text without its surrounding blank space', () => {
    expect(textProblem(`\n\n  ${'x'.repeat(MIN_TEXT_CHARS)}  \n`)).toBeNull();
    expect(sourceErrors(values({ mode: 'text', file: null, text: 'short' })).text).toBeDefined();
  });
});

describe('projectSourceType', () => {
  it('sends a PDF-plus-keywords project to the API as a PDF project', () => {
    expect(projectSourceType('pdf')).toBe('pdf');
    expect(projectSourceType('both')).toBe('pdf');
  });
});

describe('suggestTitle', () => {
  it('turns a file name into a title', () => {
    expect(suggestTitle('data_structures-notes.pdf')).toBe('Data structures notes');
  });
});

describe('the 50 MB upload limit', () => {
  it('accepts a file of exactly 50 MB and refuses one byte more, as the API does', () => {
    expect(MAX_UPLOAD_MB).toBe(50);
    expect(MAX_UPLOAD_BYTES).toBe(52_428_800);
    expect(fileProblem(pdf('big.pdf', MAX_UPLOAD_BYTES))).toBeNull();
    expect(fileProblem(pdf('big.pdf', MAX_UPLOAD_BYTES + 1))).toBe(
      'That file is over 50 MB. Choose a smaller PDF.',
    );
  });
});

/** A minimal PDF whose page tree declares `pages` pages, with an outline that also has a /Count. */
const pdfWithPages = (pages: number, outlineCount = 99): string =>
  [
    '%PDF-1.4',
    '1 0 obj << /Type /Catalog /Pages 2 0 R /Outlines 9 0 R >> endobj',
    `2 0 obj << /Kids [3 0 R] /Count ${pages} /Type /Pages >> endobj`,
    '3 0 obj << /Type /Pages /Parent 2 0 R /Kids [] /Count 1 >> endobj',
    `9 0 obj << /Type /Outlines /Count ${outlineCount} >> endobj`,
    '%%EOF',
  ].join(' ');

describe('the 50-page limit', () => {
  it('is exactly 50 pages, independent of the size limit', () => {
    expect(MAX_PDF_PAGES).toBe(50);
    for (const pages of [1, 10, 20, 49, 50]) expect(pageProblem(pages)).toBeNull();
    expect(pageProblem(51)).toBe(
      'That PDF has 51 pages; the most one upload can have is 50. Split it and upload the part you need.',
    );
    // Unknown here: the API counts the pages itself and decides.
    expect(pageProblem(null)).toBeNull();
    expect(pageProblem(undefined)).toBeNull();
  });

  it('reads the page tree root, not an outline or a child node', () => {
    expect(pdfPageCount(pdfWithPages(51))).toBe(51);
    expect(pdfPageCount(pdfWithPages(50, 400))).toBe(50);
    expect(pdfPageCount('%PDF-1.5 compressed object streams only')).toBeNull();
  });

  it('reads the count from a chosen file', async () => {
    const file = new File([pdfWithPages(51)], 'long.pdf', { type: 'application/pdf' });
    await expect(readPdfPageCount(file)).resolves.toBe(51);
  });

  it('refuses a small file with 51 pages and accepts one with 50', () => {
    const small = pdf('long.pdf', 4_000);
    expect(sourceErrors(values({ file: small, filePages: 51 })).file).toContain('51 pages');
    expect(sourceErrors(values({ file: small, filePages: 50 })).file).toBeUndefined();
    // A size problem is reported first; the two limits never hide each other's absence.
    const big = pdf('big.pdf', MAX_UPLOAD_BYTES + 1);
    expect(sourceErrors(values({ file: big, filePages: 10 })).file).toContain('over 50 MB');
  });
});
