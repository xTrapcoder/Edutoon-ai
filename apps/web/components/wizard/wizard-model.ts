import type { Language, Orientation, ProjectSourceType } from '@edutoon/contracts';
import { durationProblem, type DurationRange } from '@/lib/generation-settings';
import { INSTRUCTIONS_OFFERED, OFFERED_MODES } from '@/lib/scope';

/**
 * The create-project form: what is asked for, and the checks made before anything is sent.
 * The API checks everything again; these limits mirror its defaults so a mistake is caught
 * before an upload, with a message that says what to do.
 */

export const MAX_UPLOAD_MB = 50;
export const MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024;
/** Mirrors `MAX_PDF_PAGES` in the API: strictly 50 pages, independent of the size limit. */
export const MAX_PDF_PAGES = 50;
/** Mirrors `MAX_USER_KEYWORDS` in the API: a resource ceiling, not a topic cap - topics are read in batches. */
export const MAX_KEYWORDS = 500;
export const MAX_KEYWORD_CHARS = 120;
/** The most words one keyword may have: a word or a short phrase, never a passage. */
export const MAX_KEYWORD_WORDS = 6;
/** Entries in one action from which the person is asked to confirm (not a cap - see MAX_KEYWORDS). */
export const BULK_KEYWORD_THRESHOLD = 50;
/** What a person is asked when they submit that many keywords at once. */
export const BULK_KEYWORDS_MESSAGE =
  "You've added a large number of keywords at once. If you pasted an article or document, EduToon reads documents through PDF upload. Keywords Only is designed for individual terms and short phrases. Would you like to continue?";
/** What a person is told when an entry is over - the same sentence the API sends. */
export const KEYWORD_PHRASE_MESSAGE =
  'EduToon Keywords Only accepts keywords and short phrases, not paragraphs or article passages. If you want to create a lesson from existing content, upload your PDF instead.';
export const MAX_TITLE_CHARS = 200;
/** Mirrors `domain.pasted_text` in the API: the least and most pasted text it accepts. */
export const MIN_TEXT_CHARS = 300;
export const MAX_TEXT_CHARS = 200_000;
/** Mirrors `domain.instructions` in the API: the most instruction text it accepts. */
export const MAX_INSTRUCTIONS_CHARS = 2_000;

/**
 * Every mode the form knows. Only the four in `lib/scope.ts` are offered; `instructions`, `scan`
 * and `pptx` are kept so the model still describes projects made before 2026-10-27.
 */
export type SourceMode = 'pdf' | 'keywords' | 'both' | 'pptx' | 'text' | 'instructions' | 'scan';

/** What a person is told when a mode is not offered. */
export const MODE_UNAVAILABLE_MESSAGE =
  'That way of making a video is not offered. Upload a PDF, type keywords, do both, or paste text.';

/** Whether the wizard offers a mode at all (`lib/scope.ts`): the four offered modes only. */
export const isModeAvailable = (mode: SourceMode): boolean => OFFERED_MODES.includes(mode);

/**
 * A keywords-only lesson has no document to check against: it rests on the AI's general knowledge,
 * which the API records as exactly that and the video says aloud in its first sentence.
 */
export const usesGeneralKnowledge = (mode: SourceMode): boolean => mode === 'keywords';

export interface WizardValues {
  title: string;
  mode: SourceMode;
  file: File | null;
  keywords: string[];
  /** The pasted material, for the 'text' mode. */
  text: string;
  /** What the person asks of the lesson in their own words; blank means none. */
  instructions: string;
  orientation: Orientation;
  /** The target length in milliseconds - any whole number of seconds in range. */
  durationMs: number;
  language: Language;
  /** The chosen PDF's page count when it could be read here; null or absent when unknown. */
  filePages?: number | null;
}

export const usesPdf = (mode: SourceMode): boolean =>
  mode === 'pdf' || mode === 'both' || mode === 'instructions' || mode === 'scan';
export const usesDeck = (mode: SourceMode): boolean => mode === 'pptx';
/** Whether the project is made from an uploaded file (a PDF or a PowerPoint deck). */
export const usesFile = (mode: SourceMode): boolean => usesPdf(mode) || usesDeck(mode);
export const usesKeywords = (mode: SourceMode): boolean => mode === 'keywords' || mode === 'both';
export const usesText = (mode: SourceMode): boolean => mode === 'text';
/**
 * Whether the form shows the optional instructions box: every PDF mode does. Instructions steer
 * what is read and how it is taught; they never add a fact the PDF does not contain.
 */
export const usesInstructions = (mode: SourceMode): boolean =>
  INSTRUCTIONS_OFFERED && usesPdf(mode);

/**
 * Whether scanned pages are read by local OCR. Every PDF mode does this on its own: a page with no
 * text layer is read on this machine, so a scan needs no mode of its own.
 */
export const usesOcr = (mode: SourceMode): boolean => usesPdf(mode);

/**
 * The API source type behind a mode. Both PDF modes are PDF projects (one with keywords); a
 * keywords-only project is the API's `topic` type.
 */
export function projectSourceType(mode: SourceMode): ProjectSourceType {
  if (mode === 'pptx') return 'pptx';
  if (mode === 'text') return 'text';
  if (mode === 'keywords') return 'topic';
  return 'pdf';
}

export type FileKind = 'pdf' | 'pptx';

export const PPTX_MIME =
  'application/vnd.openxmlformats-officedocument.presentationml.presentation';

/** The kind of file a mode asks for. */
export const fileKindOf = (mode: SourceMode): FileKind => (usesDeck(mode) ? 'pptx' : 'pdf');

/** A readable problem with a chosen file, or null if it is fine. */
export function fileProblem(file: File, kind: FileKind = 'pdf'): string | null {
  const word = kind === 'pptx' ? 'PowerPoint deck' : 'PDF';
  if (kind === 'pptx') {
    if (/\.ppt$/i.test(file.name) || file.type === 'application/vnd.ms-powerpoint')
      return 'Older .ppt files are not supported. Open it in PowerPoint and save it as .pptx.';
    if (file.type !== PPTX_MIME && !/\.pptx$/i.test(file.name))
      return 'That is not a PowerPoint deck. Choose a file that ends in .pptx.';
  } else {
    const looksLikePdf = file.type === 'application/pdf' || /\.pdf$/i.test(file.name);
    if (!looksLikePdf) return 'That is not a PDF. Choose a file that ends in .pdf.';
  }
  if (file.size === 0) return `That file is empty. Choose a different ${word}.`;
  if (file.size > MAX_UPLOAD_BYTES)
    return `That file is over ${MAX_UPLOAD_MB} MB. Choose a smaller ${word}.`;
  return null;
}

/** A readable problem with a PDF's page count, or null if it is within the limit or unknown. */
export function pageProblem(pages: number | null | undefined): string | null {
  if (pages == null || pages <= MAX_PDF_PAGES) return null;
  return `That PDF has ${pages} pages; the most one upload can have is ${MAX_PDF_PAGES}. Split it and upload the part you need.`;
}

/**
 * The page count a PDF's own page tree declares, read from its raw bytes, or null when it cannot be
 * found here (the page tree can sit in a compressed object stream). A best-effort early warning
 * only: the API counts the pages itself and refuses a PDF over the limit whatever this says.
 */
export function pdfPageCount(raw: string): number | null {
  let largest: number | null = null;
  for (const match of raw.matchAll(/\/Count\s+(\d+)/g)) {
    const at = match.index ?? 0;
    const start = raw.lastIndexOf('<<', at);
    const end = raw.indexOf('>>', at);
    if (start < 0 || end < 0) continue;
    // The page tree's root counts every page; outline dictionaries also carry /Count, so only a
    // dictionary of /Type /Pages is read.
    if (!/\/Type\s*\/Pages\b/.test(raw.slice(start, end))) continue;
    const count = Number(match[1]);
    if (largest === null || count > largest) largest = count;
  }
  return largest;
}

/** Read a chosen PDF's page count in the browser (see {@link pdfPageCount}); null when unknown. */
export async function readPdfPageCount(file: Blob): Promise<number | null> {
  try {
    const buffer = await file.arrayBuffer();
    return pdfPageCount(new TextDecoder('latin1').decode(buffer));
  } catch {
    return null;
  }
}

/** Split typed or pasted text into keywords: commas, semicolons and new lines separate them. */
export function splitKeywords(raw: string): string[] {
  return raw
    .split(/[,;\n]/)
    .map((part) => part.replace(/\s+/g, ' ').trim())
    .filter((part) => part.length > 0);
}

/** Whether `raw` has enough entries (`BULK_KEYWORD_THRESHOLD`) to be confirmed before it is added. */
export function needsBulkConfirmation(raw: string): boolean {
  return splitKeywords(raw).length >= BULK_KEYWORD_THRESHOLD;
}

/** How many words an entry has: runs of non-whitespace, the way the API counts them. */
export function keywordWordCount(entry: string): number {
  return entry.match(/\S+/g)?.length ?? 0;
}

/**
 * The entries of typed or pasted text (split by `splitKeywords`) that are over the word limit.
 * Each entry is judged on its own - the whole input may be as long as it likes. Never shortened.
 */
export function overlongKeywordEntries(raw: string): string[] {
  return splitKeywords(raw).filter((entry) => keywordWordCount(entry) > MAX_KEYWORD_WORDS);
}

export interface KeywordMerge {
  keywords: string[];
  /** Entries over `MAX_KEYWORD_WORDS` words: refused whole, in the order given. */
  tooManyWords: string[];
  tooLong: number;
  duplicates: number;
  overLimit: number;
}

/** Add typed text to the keyword list: case-insensitive duplicates, over-long and surplus ones are refused. */
export function mergeKeywords(current: readonly string[], raw: string): KeywordMerge {
  const keywords = [...current];
  const seen = new Set(keywords.map((keyword) => keyword.toLowerCase()));
  const tooManyWords: string[] = [];
  let tooLong = 0;
  let duplicates = 0;
  let overLimit = 0;

  for (const candidate of splitKeywords(raw)) {
    if (keywordWordCount(candidate) > MAX_KEYWORD_WORDS) {
      tooManyWords.push(candidate);
    } else if (candidate.length > MAX_KEYWORD_CHARS) {
      tooLong += 1;
    } else if (seen.has(candidate.toLowerCase())) {
      duplicates += 1;
    } else if (keywords.length >= MAX_KEYWORDS) {
      overLimit += 1;
    } else {
      keywords.push(candidate);
      seen.add(candidate.toLowerCase());
    }
  }
  return { keywords, tooManyWords, tooLong, duplicates, overLimit };
}

/** "data_structures-notes.pdf" becomes "Data structures notes". */
export function suggestTitle(fileName: string): string {
  const stem = fileName
    .replace(/\.(pdf|pptx)$/i, '')
    .replace(/[_-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return stem.length === 0 ? '' : stem.charAt(0).toUpperCase() + stem.slice(1);
}

/** A readable problem with pasted text, or null if it is fine. The API cleans the text first. */
export function textProblem(text: string): string | null {
  const length = text.trim().length;
  if (length === 0) return 'Paste the material you want explained.';
  if (length < MIN_TEXT_CHARS)
    return `Paste at least ${MIN_TEXT_CHARS} characters so there is enough to check a video against - you have ${length}.`;
  if (length > MAX_TEXT_CHARS)
    return `That is ${length.toLocaleString('en-GB')} characters; the limit is ${MAX_TEXT_CHARS.toLocaleString('en-GB')}. Paste the parts you need.`;
  return null;
}

export interface SourceErrors {
  title?: string;
  mode?: string;
  file?: string;
  text?: string;
  keywords?: string;
  instructions?: string;
}

/** A readable problem with instruction text, or null if it is fine (blank is checked separately). */
export function instructionsProblem(text: string): string | null {
  const length = text.replace(/\s+/g, ' ').trim().length;
  return length > MAX_INSTRUCTIONS_CHARS
    ? `Keep the instructions under ${MAX_INSTRUCTIONS_CHARS.toLocaleString('en-GB')} characters - you have ${length.toLocaleString('en-GB')}.`
    : null;
}

export function sourceErrors(values: WizardValues): SourceErrors {
  const errors: SourceErrors = {};
  const title = values.title.trim();
  if (title.length === 0) errors.title = 'Give your project a name.';
  else if (title.length > MAX_TITLE_CHARS)
    errors.title = `Keep the name under ${MAX_TITLE_CHARS} characters.`;

  if (!isModeAvailable(values.mode)) errors.mode = MODE_UNAVAILABLE_MESSAGE;

  if (usesFile(values.mode)) {
    const kind = fileKindOf(values.mode);
    if (!values.file)
      errors.file =
        kind === 'pptx' ? 'Choose a PowerPoint deck to upload.' : 'Choose a PDF to upload.';
    else {
      const problem =
        fileProblem(values.file, kind) ?? (kind === 'pdf' ? pageProblem(values.filePages) : null);
      if (problem) errors.file = problem;
    }
  }
  if (usesText(values.mode)) {
    const problem = textProblem(values.text);
    if (problem) errors.text = problem;
  }
  if (usesKeywords(values.mode) && values.keywords.length === 0) {
    errors.keywords =
      values.mode === 'keywords'
        ? 'Add the topics you want explained.'
        : 'Add at least one keyword.';
  }
  if (usesInstructions(values.mode)) {
    const problem = instructionsProblem(values.instructions);
    if (problem) errors.instructions = problem;
  }
  return errors;
}

export const hasErrors = (errors: object): boolean => Object.keys(errors).length > 0;

export function settingsErrors(values: WizardValues, range: DurationRange): { duration?: string } {
  const problem = durationProblem(values.durationMs, range);
  return problem === null ? {} : { duration: problem };
}
