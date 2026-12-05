'use client';

import { Plus, X } from 'lucide-react';
import { useId, useState, type KeyboardEvent } from 'react';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/field';
import {
  BULK_KEYWORDS_MESSAGE,
  KEYWORD_PHRASE_MESSAGE,
  keywordWordCount,
  MAX_KEYWORD_CHARS,
  MAX_KEYWORD_WORDS,
  MAX_KEYWORDS,
  mergeKeywords,
  needsBulkConfirmation,
  overlongKeywordEntries,
  splitKeywords,
} from './wizard-model';

/** How many refused entries are quoted; the rest are counted. */
const ENTRIES_SHOWN = 5;

interface KeywordInputProps {
  keywords: string[];
  onChange: (keywords: string[]) => void;
  error?: string | null;
  disabled?: boolean;
  /** Text typed but not yet added is reported here, so a step can add it when the person moves on. */
  onDraftChange?: (draft: string) => void;
}

/** Type a topic and press Enter (or a comma) to add it; paste a list and it is split for you. */
export function KeywordInput({
  keywords,
  onChange,
  error,
  disabled,
  onDraftChange,
}: KeywordInputProps) {
  const inputId = useId();
  const hintId = useId();
  const errorId = useId();
  const [draft, setDraft] = useState('');
  const [notice, setNotice] = useState<string | null>(null);
  // Text of 50 or more entries submitted at once, held until the person confirms (or cancels).
  // It is reported to the parent as the draft, so a step cannot move on past it unasked.
  const [held, setHeld] = useState<string | null>(null);

  const setDraftValue = (value: string) => {
    setDraft(value);
    onDraftChange?.(value);
  };

  const commit = (raw: string, confirmed = false) => {
    if (raw.trim().length === 0) return;
    if (!confirmed && needsBulkConfirmation(raw)) {
      setHeld(raw);
      setDraft('');
      onDraftChange?.(raw);
      return;
    }
    const merged = mergeKeywords(keywords, raw);
    onChange(merged.keywords);
    // An entry over the word limit is never shortened or dropped: it stays in the box, with the
    // others gone, so the person can correct it (or remove it).
    setDraftValue(merged.tooManyWords.join(', '));

    const problems: string[] = [];
    if (merged.duplicates > 0) problems.push(`${merged.duplicates} already added`);
    if (merged.tooLong > 0) problems.push(`${merged.tooLong} over ${MAX_KEYWORD_CHARS} characters`);
    if (merged.overLimit > 0)
      problems.push(`${merged.overLimit} over the limit of ${MAX_KEYWORDS}`);
    setNotice(problems.length > 0 ? `Not added: ${problems.join(', ')}.` : null);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'Enter' || event.key === ',') {
      event.preventDefault();
      commit(draft);
    } else if (event.key === 'Backspace' && draft === '' && keywords.length > 0) {
      onChange(keywords.slice(0, -1));
    }
  };

  const confirmHeld = () => {
    if (held === null) return;
    const text = held;
    setHeld(null);
    commit(text, true);
  };
  const cancelHeld = () => {
    setHeld(null);
    setDraftValue('');
  };

  const atLimit = keywords.length >= MAX_KEYWORDS;
  const overlong = overlongKeywordEntries(draft);

  return (
    <div className="space-y-3">
      <div className="flex gap-2">
        <div className="flex-1">
          <label htmlFor={inputId} className="sr-only">
            Add a keyword
          </label>
          <Input
            id={inputId}
            value={draft}
            disabled={disabled || atLimit || held !== null}
            placeholder={atLimit ? 'Keyword limit reached' : 'Type a topic, then press Enter'}
            aria-describedby={[hintId, error ? errorId : null].filter(Boolean).join(' ')}
            aria-invalid={error || overlong.length > 0 ? true : undefined}
            onChange={(event) => setDraftValue(event.target.value)}
            onKeyDown={onKeyDown}
            onPaste={(event) => {
              const text = event.clipboardData.getData('text');
              if (/[,;\n]/.test(text)) {
                event.preventDefault();
                commit(draft + text);
              }
            }}
          />
        </div>
        <Button
          variant="secondary"
          onClick={() => commit(draft)}
          disabled={
            disabled || atLimit || held !== null || draft.trim() === '' || overlong.length > 0
          }
          leadingIcon={<Plus className="size-4" aria-hidden />}
          aria-label="Add keyword"
        >
          Add
        </Button>
      </div>
      <p id={hintId} className="text-[13px] text-ink-500">
        {keywords.length} of {MAX_KEYWORDS} added. Separate several with commas. Each keyword is a
        word or short phrase of at most {MAX_KEYWORD_WORDS} words.
      </p>
      {held !== null ? (
        <div
          role="alertdialog"
          aria-label="Confirm a large number of keywords"
          data-testid="bulk-keyword-confirmation"
          className="space-y-2 rounded-md border border-warning-100 bg-warning-50 p-3 text-[13px]"
        >
          <p className="font-medium text-warning-700">{BULK_KEYWORDS_MESSAGE}</p>
          <p className="text-ink-600">
            {splitKeywords(held).length} keywords are waiting to be added.
          </p>
          <div className="flex gap-2">
            <Button size="sm" onClick={confirmHeld} disabled={disabled}>
              Continue
            </Button>
            <Button size="sm" variant="secondary" onClick={cancelHeld}>
              Cancel
            </Button>
          </div>
        </div>
      ) : null}
      {overlong.length > 0 ? (
        <div role="alert" data-testid="keyword-phrase-error" className="space-y-1.5 text-[13px]">
          <p className="font-medium text-danger-700">{KEYWORD_PHRASE_MESSAGE}</p>
          <p className="text-danger-700">
            Over {MAX_KEYWORD_WORDS} words - shorten or remove{' '}
            {overlong.length === 1 ? 'this entry' : `these ${overlong.length} entries`}:
          </p>
          <ul className="list-disc space-y-0.5 pl-5 text-ink-700">
            {overlong.slice(0, ENTRIES_SHOWN).map((entry) => (
              <li key={entry} className="break-words">
                &ldquo;{entry.length > 80 ? `${entry.slice(0, 80)}…` : entry}&rdquo; (
                {keywordWordCount(entry)} words)
              </li>
            ))}
          </ul>
          {overlong.length > ENTRIES_SHOWN ? (
            <p className="text-ink-600">and {overlong.length - ENTRIES_SHOWN} more.</p>
          ) : null}
        </div>
      ) : null}
      {notice ? (
        <p role="status" className="text-[13px] font-medium text-warning-700">
          {notice}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} role="alert" className="text-[13px] font-medium text-danger-700">
          {error}
        </p>
      ) : null}
      {keywords.length > 0 ? (
        <ul className="flex flex-wrap gap-2" aria-label="Keywords added">
          {keywords.map((keyword) => (
            <li
              key={keyword}
              className="inline-flex max-w-full items-center gap-1 rounded-full bg-brand-50 py-1 pr-1 pl-3 text-sm font-medium text-brand-800"
            >
              <span className="truncate">{keyword}</span>
              <button
                type="button"
                disabled={disabled}
                onClick={() => onChange(keywords.filter((existing) => existing !== keyword))}
                aria-label={`Remove ${keyword}`}
                className="rounded-full p-1 text-brand-600 hover:bg-brand-100 hover:text-brand-900 disabled:opacity-50"
              >
                <X className="size-3.5" aria-hidden />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
