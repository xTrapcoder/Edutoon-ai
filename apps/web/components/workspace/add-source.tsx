'use client';

import { ClipboardPaste, FileUp, Plus } from 'lucide-react';
import { useRef, useState } from 'react';
import { toast } from 'sonner';
import { FileDropzone } from '@/components/wizard/file-dropzone';
import { KeywordInput } from '@/components/wizard/keyword-input';
import {
  fileProblem,
  mergeKeywords,
  needsBulkConfirmation,
  overlongKeywordEntries,
  pageProblem,
  readPdfPageCount,
  textProblem,
  type FileKind,
} from '@/components/wizard/wizard-model';
import { Button } from '@/components/ui/button';
import { Alert } from '@/components/ui/feedback';
import { Field, Textarea } from '@/components/ui/field';
import { describeError } from '@/lib/api/errors';
import { useAddKeywords, usePasteText, useUploadSource } from '@/lib/api/queries';

/**
 * Upload a PDF or a PowerPoint deck to an existing project - for one that has none yet, or
 * whose upload failed.
 */
export function AddSourceForm({ projectId, kind = 'pdf' }: { projectId: string; kind?: FileKind }) {
  const word = kind === 'pptx' ? 'deck' : 'PDF';
  const [file, setFile] = useState<File | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const upload = useUploadSource(projectId);

  const chosen = useRef<File | null>(null);

  const choose = (next: File | null) => {
    chosen.current = next;
    setFile(next);
    const problem = next ? fileProblem(next, kind) : null;
    setProblem(problem);
    upload.reset();
    if (next && !problem && kind === 'pdf') {
      void readPdfPageCount(next).then((pages) => {
        // Only for the file still chosen: a later choice replaces this count.
        if (chosen.current === next) setProblem(pageProblem(pages));
      });
    }
  };

  const submit = () => {
    if (!file || problem) return;
    upload.mutate(file, {
      onSuccess: (source) => {
        setFile(null);
        if (source.status === 'failed') {
          toast.error(`We couldn't read that ${word}`);
        } else {
          toast.success(kind === 'pptx' ? 'Deck added' : 'PDF added');
        }
      },
    });
  };

  const copy = upload.isError
    ? describeError(upload.error, { action: `upload that ${word}` })
    : null;

  return (
    <div className="space-y-4">
      <FileDropzone
        kind={kind}
        file={file}
        onChange={choose}
        error={problem}
        disabled={upload.isPending}
      />
      {copy ? (
        <Alert tone="danger" title={copy.title}>
          {copy.message}
        </Alert>
      ) : null}
      {upload.isPending ? (
        <p role="status" className="text-sm text-ink-600">
          Uploading and reading your {word}. A long document can take a minute.
        </p>
      ) : null}
      <Button
        onClick={submit}
        loading={upload.isPending}
        disabled={!file || problem !== null}
        leadingIcon={<FileUp className="size-4" aria-hidden />}
      >
        Upload {word}
      </Button>
    </div>
  );
}

/** Paste the material for a project made from pasted text that has none yet. */
export function PasteTextForm({ projectId, title }: { projectId: string; title: string }) {
  const [text, setText] = useState('');
  const [showProblem, setShowProblem] = useState(false);
  const paste = usePasteText(projectId);
  const problem = textProblem(text);

  const submit = () => {
    if (problem) {
      setShowProblem(true);
      return;
    }
    paste.mutate(
      { title, text },
      {
        onSuccess: () => {
          setText('');
          setShowProblem(false);
          toast.success('Text added');
        },
      },
    );
  };

  const copy = paste.isError ? describeError(paste.error, { action: 'add that text' }) : null;

  return (
    <div className="space-y-4">
      <Field
        label="Your text"
        required
        error={showProblem ? problem : null}
        hint="Every claim in the video is checked against all of this text, and nothing is added from outside it. The topics are found from all of the text."
      >
        {(control) => (
          <Textarea
            {...control}
            rows={10}
            value={text}
            disabled={paste.isPending}
            placeholder="Paste or type the material here"
            onChange={(event) => {
              setText(event.target.value);
              paste.reset();
            }}
          />
        )}
      </Field>
      {copy ? (
        <Alert tone="danger" title={copy.title}>
          {copy.message}
        </Alert>
      ) : null}
      <Button
        onClick={submit}
        loading={paste.isPending}
        leadingIcon={<ClipboardPaste className="size-4" aria-hidden />}
      >
        Add text
      </Button>
    </div>
  );
}

/** Add keywords to an existing project. Each becomes a topic of the person's own. */
export function AddKeywordsForm({
  projectId,
  disabled,
  disabledReason,
}: {
  projectId: string;
  disabled?: boolean;
  disabledReason?: string;
}) {
  const [keywords, setKeywords] = useState<string[]>([]);
  const [draft, setDraft] = useState('');
  const add = useAddKeywords(projectId);

  const pending = mergeKeywords(keywords, draft).keywords;
  // An entry over the word limit stays in the box with its message; it is never dropped or cut.
  // Likewise a large paste waiting for the person to confirm it.
  const blocked = overlongKeywordEntries(draft).length > 0 || needsBulkConfirmation(draft);

  const submit = () => {
    if (pending.length === 0 || blocked) return;
    add.mutate(pending, {
      onSuccess: () => {
        setKeywords([]);
        setDraft('');
        toast.success(pending.length === 1 ? 'Keyword added' : `${pending.length} keywords added`);
      },
    });
  };

  const copy = add.isError ? describeError(add.error, { action: 'add those keywords' }) : null;

  return (
    <div className="space-y-4">
      <KeywordInput
        keywords={keywords}
        onChange={(next) => {
          setKeywords(next);
          add.reset();
        }}
        onDraftChange={setDraft}
        disabled={disabled || add.isPending}
      />
      {disabled && disabledReason ? (
        <p className="text-[13px] text-ink-500">{disabledReason}</p>
      ) : null}
      {copy ? (
        <Alert tone="danger" title={copy.title}>
          {copy.message}
        </Alert>
      ) : null}
      <Button
        onClick={submit}
        loading={add.isPending}
        disabled={disabled || pending.length === 0 || blocked}
        leadingIcon={<Plus className="size-4" aria-hidden />}
      >
        Add {pending.length > 1 ? `${pending.length} keywords` : 'keyword'}
      </Button>
    </div>
  );
}
