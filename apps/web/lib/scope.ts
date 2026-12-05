/**
 * What the product offers, decided in one place.
 *
 * EduToon AI offers four ways to make a video. Three since 2026-10-27 (the owner's decision), and
 * pasted text as a fourth again since 2026-11-16 (the owner's decision):
 *
 * - **PDF -> video** (`pdf`): every claim is checked against the PDF. A scanned PDF is still a PDF -
 *   pages with no text of their own are read by local OCR - and instructions are an optional field.
 * - **Keywords -> video** (`keywords`): there is no document to check against, so the lesson rests
 *   on the AI's general knowledge. The API records those statements as exactly that (never
 *   "supported"), the video says so in its first sentence and every page labels it.
 * - **PDF + keywords -> video** (`both`): a PDF project whose keywords focus the lesson.
 * - **Pasted text -> video** (`text`): notes, an article or a chapter pasted in. It is cleaned,
 *   cut into passages and indexed like a PDF, so every claim is checked against it and nothing
 *   is added from outside. The wizard asks for nothing but the text (no keywords, no
 *   instructions); instructions can still be added later in the workspace.
 *
 * The separate "PDF + instructions" and "scanned PDF" cards are not modes of their own: OCR and
 * instructions live inside the PDF modes. A PowerPoint deck project is dormant
 * (`PPTX_PROJECTS_ENABLED`, off by default on the server).
 */
export type OfferedMode = 'pdf' | 'keywords' | 'both' | 'text';

export const OFFERED_MODES: readonly string[] = ['pdf', 'keywords', 'both', 'text'];

/** Whether PDF projects take optional instructions (`INSTRUCTIONS_ENABLED` on the server). */
export const INSTRUCTIONS_OFFERED = true;
