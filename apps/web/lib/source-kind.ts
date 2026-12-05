import type { Project } from '@edutoon/contracts';

/**
 * What a project's source is made of, in the words the screens use.
 *
 * The three supported modes are PDF Only, PDF + Keywords (both `source_type: 'pdf'`: the keywords
 * only steer which topics are taught, the document is still the evidence) and Keywords Only
 * (`source_type: 'topic'`, an openly labelled general-knowledge lesson with no document and no
 * file upload). Older projects may also be built from a PowerPoint deck (`'pptx'`) or from text
 * the person pasted (`'text'`); neither is offered when creating a project.
 *
 * A PDF has pages and a deck has slides; the pipeline treats both the same way - one chunk of
 * evidence each - so only the wording and the file type differ. Everything that used to ask "is
 * it a PDF?" asks :func:`isFileProject` instead.
 */

type HasSource = Pick<Project, 'source_type'>;

export const isDeckProject = (project: HasSource): boolean => project.source_type === 'pptx';

export const isTextProject = (project: HasSource): boolean => project.source_type === 'text';

/**
 * A project that is built from a source (a PDF, a deck or pasted text), not from keywords alone.
 * Pasted text is stored and chunked like a file, so everything downstream treats it the same.
 */
export const isFileProject = (project: HasSource): boolean =>
  project.source_type === 'pdf' || project.source_type === 'pptx' || project.source_type === 'text';

/**
 * A project built from keywords alone (`source_type: 'topic'`). Its keywords are its topics, each
 * one starts as "Needs review", and nothing downstream runs until every one has a decision - the
 * API enforces the same rule (`domain.topic_tree.topics_needing_review`).
 */
export const isKeywordsOnlyProject = (project: HasSource): boolean =>
  project.source_type === 'topic';

export interface SourceWords {
  /** "PDF" or "PowerPoint deck" - what the person uploads. */
  file: string;
  /** "PDF" or "presentation" - what it is called mid-sentence. */
  noun: string;
  /** "page" or "slide". */
  unit: string;
  /** "Page" or "Slide", for a label. */
  Unit: 'Page' | 'Slide';
}

const PDF_WORDS: SourceWords = { file: 'PDF', noun: 'PDF', unit: 'page', Unit: 'Page' };
const DECK_WORDS: SourceWords = {
  file: 'PowerPoint deck',
  noun: 'presentation',
  unit: 'slide',
  Unit: 'Slide',
};

// A pasted chunk has no page number, so `Unit` is never shown for it; the type needs one.
const TEXT_WORDS: SourceWords = {
  file: 'pasted text',
  noun: 'text',
  unit: 'section',
  Unit: 'Page',
};

export const sourceWords = (project: HasSource): SourceWords =>
  isDeckProject(project) ? DECK_WORDS : isTextProject(project) ? TEXT_WORDS : PDF_WORDS;
