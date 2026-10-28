/**
 * What the product offers, decided in one place.
 *
 * Since 2026-10-27 EduToon AI offers exactly three ways to make a video (the owner's decision):
 *
 * - **PDF -> video** (`pdf`): every claim is checked against the PDF. A scanned PDF is still a PDF -
 *   pages with no text of their own are read by local OCR - and instructions are an optional field.
 * - **Keywords -> video** (`keywords`): there is no document to check against, so the lesson rests
 *   on the AI's general knowledge. The API records those statements as exactly that (never
 *   "supported"), the video says so in its first sentence and every page labels it.
 * - **PDF + keywords -> video** (`both`): a PDF project whose keywords focus the lesson.
 *
 * Pasted text, the separate "PDF + instructions" and "scanned PDF" cards are no longer offered as
 * modes of their own: OCR and instructions live inside the PDF modes, and the API still accepts
 * pasted-text projects so existing ones keep working. A PowerPoint deck project is dormant
 * (`PPTX_PROJECTS_ENABLED`, off by default on the server).
 */
export type OfferedMode = 'pdf' | 'keywords' | 'both';

export const OFFERED_MODES: readonly string[] = ['pdf', 'keywords', 'both'];

/** Whether PDF projects take optional instructions (`INSTRUCTIONS_ENABLED` on the server). */
export const INSTRUCTIONS_OFFERED = true;
