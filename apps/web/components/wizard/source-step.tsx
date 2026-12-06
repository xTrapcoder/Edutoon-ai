'use client';

import {
  ClipboardPaste,
  FilePlus2,
  FileText,
  Presentation,
  Tags,
  TriangleAlert,
} from 'lucide-react';
import { useId, useRef } from 'react';
import { Badge } from '@/components/ui/badge';
import { Card, CardBody, CardHeader } from '@/components/ui/card';
import { Field, Input, Textarea } from '@/components/ui/field';
import { RadioCard } from '@/components/ui/radio-card';
import { FileDropzone } from './file-dropzone';
import { KeywordInput } from './keyword-input';
import {
  fileKindOf,
  isModeAvailable,
  MODE_UNAVAILABLE_MESSAGE,
  MAX_INSTRUCTIONS_CHARS,
  MAX_TEXT_CHARS,
  MAX_TITLE_CHARS,
  MIN_TEXT_CHARS,
  readPdfPageCount,
  suggestTitle,
  usesDeck,
  usesGeneralKnowledge,
  usesFile,
  usesInstructions,
  usesKeywords,
  usesOcr,
  usesText,
  type SourceErrors,
  type SourceMode,
  type WizardValues,
} from './wizard-model';

interface SourceStepProps {
  values: WizardValues;
  errors: SourceErrors;
  disabled?: boolean;
  onChange: (patch: Partial<WizardValues>) => void;
  onTitleEdited: () => void;
  titleTouched: boolean;
  onKeywordDraftChange: (draft: string) => void;
}

const MODES: readonly {
  value: SourceMode;
  title: string;
  description: string;
  icon: typeof FileText;
}[] = [
  {
    value: 'pdf',
    title: 'PDF → Video',
    description:
      'Upload your study material. Every claim is checked against it; scanned pages are read on this machine.',
    icon: FileText,
  },
  {
    value: 'keywords',
    title: 'Keywords → Video',
    description:
      "Type the topics. Explained from the AI's general knowledge - labelled as not checked against a document.",
    icon: Tags,
  },
  {
    value: 'both',
    title: 'PDF + Keywords → Video',
    description:
      'Upload a PDF and add keywords - a focused video on those topics, checked against the PDF.',
    icon: FilePlus2,
  },
  {
    value: 'text',
    title: 'Paste text → Video',
    description:
      'Paste notes, an article or a chapter. Every claim is checked against it - nothing is added from outside.',
    icon: ClipboardPaste,
  },
  {
    value: 'pptx',
    title: 'PowerPoint deck',
    description: 'Upload a .pptx - explained as one continuous lesson',
    icon: Presentation,
  },
];

export function SourceStep({
  values,
  errors,
  disabled,
  onChange,
  onTitleEdited,
  titleTouched,
  onKeywordDraftChange,
}: SourceStepProps) {
  const name = useId();
  const chosenFile = useRef<File | null>(null);

  return (
    <div className="space-y-6">
      <Card>
        <CardBody>
          <Field
            label="Project title"
            required
            hint="A name you will recognise later, such as the chapter or course."
            error={errors.title}
          >
            {(control) => (
              <Input
                {...control}
                value={values.title}
                maxLength={MAX_TITLE_CHARS}
                disabled={disabled}
                placeholder="For example: Computer Networks Fundamentals"
                autoComplete="off"
                onChange={(event) => {
                  onTitleEdited();
                  onChange({ title: event.target.value });
                }}
              />
            )}
          </Field>
        </CardBody>
      </Card>

      <Card>
        <fieldset disabled={disabled}>
          <CardHeader
            title={<legend className="contents">Choose your content source</legend>}
            description="What should the video be about?"
          />
          <CardBody className="space-y-6">
            <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
              {MODES.filter((mode) => isModeAvailable(mode.value)).map((mode) => (
                <RadioCard
                  key={mode.value}
                  name={`${name}-mode`}
                  value={mode.value}
                  checked={values.mode === mode.value}
                  disabled={!isModeAvailable(mode.value)}
                  onChange={() => onChange({ mode: mode.value })}
                  icon={<mode.icon className="size-5" aria-hidden />}
                  title={mode.title}
                  badge={
                    isModeAvailable(mode.value) ? undefined : <Badge tone="warning">Not yet</Badge>
                  }
                  description={mode.description}
                />
              ))}
            </div>
            <p className="text-[13px] text-ink-500">
              With a PDF, every claim in the video is checked against it and nothing is added from
              outside; add keywords to focus the video on those topics, and a keyword your PDF says
              nothing about is reported to you and left out, never invented. With keywords alone
              there is no document to check against, so the lesson is the AI&apos;s general
              knowledge - and it says so. Pasted text plays the part of the PDF: every claim is
              checked against it.
            </p>
            {errors.mode ? (
              <p role="alert" className="text-[13px] font-medium text-danger-700">
                {errors.mode || MODE_UNAVAILABLE_MESSAGE}
              </p>
            ) : null}

            <div
              className={
                usesFile(values.mode) && usesKeywords(values.mode)
                  ? 'grid gap-8 lg:grid-cols-2'
                  : ''
              }
            >
              {usesFile(values.mode) ? (
                <section aria-labelledby={`${name}-pdf`} className="space-y-3">
                  <h3 id={`${name}-pdf`} className="text-sm font-semibold text-ink-950">
                    {usesDeck(values.mode) ? 'Upload PowerPoint deck' : 'Upload PDF document'}
                  </h3>
                  {usesDeck(values.mode) ? (
                    <p className="text-[13px] text-ink-500">
                      Each slide is read as it is - title, bullets, tables and speaker notes - and
                      explained as one connected lesson, in the order of your deck.
                    </p>
                  ) : null}
                  {usesOcr(values.mode) ? (
                    <p className="text-[13px] text-ink-500">
                      A scanned or photographed PDF works too: pages with no text of their own are
                      read by OCR on this machine; nothing is sent elsewhere. Words that cannot be
                      read are left out, never guessed. Large documents are read in full, part by
                      part, so no topic is left out because of its length.
                    </p>
                  ) : null}
                  <FileDropzone
                    kind={fileKindOf(values.mode)}
                    file={values.file}
                    error={errors.file}
                    disabled={disabled}
                    onChange={(file) => {
                      chosenFile.current = file;
                      onChange({
                        file,
                        filePages: null,
                        ...(file && !titleTouched && values.title.trim() === ''
                          ? { title: suggestTitle(file.name) }
                          : {}),
                      });
                      if (file && fileKindOf(values.mode) === 'pdf') {
                        void readPdfPageCount(file).then((filePages) => {
                          // Only for the file still chosen: a later choice replaces this count.
                          if (chosenFile.current === file) onChange({ filePages });
                        });
                      }
                    }}
                  />
                </section>
              ) : null}

              {usesText(values.mode) ? (
                <section aria-labelledby={`${name}-text`} className="space-y-3">
                  <h3 id={`${name}-text`} className="text-sm font-semibold text-ink-950">
                    Paste your material
                  </h3>
                  <p className="text-[13px] text-ink-500">
                    Paste the text the video should be about - notes, an article, a chapter. Every
                    claim in the video is checked against it, and nothing is added from outside. A
                    topic name on its own is not enough: there would be nothing to check against.
                    The topics are found from all of the text, and every claim is verified against
                    it.
                  </p>
                  <Field
                    label="Your text"
                    required
                    error={errors.text}
                    hint={`${values.text.trim().length.toLocaleString('en-GB')} characters - at least ${MIN_TEXT_CHARS}, at most ${MAX_TEXT_CHARS.toLocaleString('en-GB')}.`}
                  >
                    {(control) => (
                      <Textarea
                        {...control}
                        rows={12}
                        value={values.text}
                        disabled={disabled}
                        placeholder="Paste or type the material here"
                        onChange={(event) => onChange({ text: event.target.value })}
                      />
                    )}
                  </Field>
                </section>
              ) : null}

              {usesKeywords(values.mode) ? (
                <section aria-labelledby={`${name}-keywords`} className="space-y-3">
                  <h3 id={`${name}-keywords`} className="text-sm font-semibold text-ink-950">
                    {usesGeneralKnowledge(values.mode) ? 'Your topics' : 'Add keywords'}
                  </h3>
                  {usesGeneralKnowledge(values.mode) ? (
                    <div
                      role="note"
                      className="flex gap-2 rounded-md border border-warning-100 bg-warning-50 p-3 text-[13px] text-warning-700"
                    >
                      <TriangleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
                      <p>
                        With no document, the lesson is explained from the AI&apos;s general
                        knowledge. Its statements are labelled as not checked against a source, the
                        video says so in its first sentence, and figures or names no statement
                        contains are still never added. Check it before you share it.
                      </p>
                    </div>
                  ) : (
                    <p className="text-[13px] text-ink-500">
                      Topics you definitely want covered, taught from your PDF. A keyword your PDF
                      says nothing about is reported to you, never taught as if the PDF said it.
                    </p>
                  )}
                  <KeywordInput
                    keywords={values.keywords}
                    onChange={(keywords) => onChange({ keywords })}
                    error={errors.keywords}
                    disabled={disabled}
                    onDraftChange={onKeywordDraftChange}
                  />
                </section>
              ) : null}
            </div>
          </CardBody>
        </fieldset>
      </Card>

      {usesInstructions(values.mode) ? (
        <Card>
          <CardBody>
            <Field
              label="Instructions (optional)"
              error={errors.instructions}
              hint={`Tell us how you want the lesson, in your own words - for example "Make it suitable for a beginner", "Explain the difficult concepts with simple examples" or "Focus only on pages 3 to 4". They guide the topics, the script and the scenes; they can never add a fact your source does not contain. ${values.instructions.trim().length.toLocaleString('en-GB')} of ${MAX_INSTRUCTIONS_CHARS.toLocaleString('en-GB')} characters.`}
            >
              {(control) => (
                <Textarea
                  {...control}
                  rows={3}
                  value={values.instructions}
                  disabled={disabled}
                  placeholder="For example: Make it suitable for a beginner and explain every term."
                  onChange={(event) => onChange({ instructions: event.target.value })}
                />
              )}
            </Field>
          </CardBody>
        </Card>
      ) : null}
    </div>
  );
}
