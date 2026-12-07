'use client';

import { Check, ClipboardCheck, RotateCcw, X } from 'lucide-react';
import { useState } from 'react';
import { toast } from 'sonner';
import type { Topic, TopicStatus } from '@edutoon/contracts';
import { Button } from '@/components/ui/button';
import { Alert } from '@/components/ui/feedback';
import { Modal } from '@/components/ui/modal';
import { describeError } from '@/lib/api/errors';
import { useDecideTopics } from '@/lib/api/queries';
import { cn } from '@/lib/cn';
import { pluralise } from '@/lib/format';
import type { TopicCounts } from './topic-tree';

const TILES: readonly {
  key: keyof TopicCounts;
  label: string;
  accent: string;
}[] = [
  { key: 'total', label: 'Total', accent: 'text-ink-950' },
  { key: 'accepted', label: 'Accepted', accent: 'text-success-700' },
  { key: 'toReview', label: 'Needs review', accent: 'text-brand-700' },
  { key: 'rejected', label: 'Rejected', accent: 'text-danger-700' },
];

/** Total, Accepted, Needs review and Rejected, always from the topics as stored. */
export function TopicCountTiles({ counts }: { counts: TopicCounts }) {
  return (
    <dl
      aria-label="Topic decisions"
      aria-live="polite"
      className="grid grid-cols-2 gap-3 sm:grid-cols-4"
    >
      {TILES.map((tile) => (
        <div
          key={tile.key}
          className="rounded-lg border border-line bg-surface px-4 py-3"
          data-testid={`count-${tile.key}`}
        >
          <dt className="text-xs font-semibold tracking-wide text-ink-500 uppercase">
            {tile.label}
          </dt>
          <dd className={cn('mt-1 text-2xl font-semibold tabular-nums', tile.accent)}>
            {counts[tile.key]}
          </dd>
        </div>
      ))}
    </dl>
  );
}

interface BulkAction {
  /** The decision every named topic receives. */
  status: TopicStatus;
  /** The topics it applies to. */
  ids: string[];
  button: string;
  title: string;
  done: string;
  icon: typeof Check;
}

/**
 * The decisions for a whole keyword list at once. With a few hundred keywords, one click per topic
 * is not a review anyone can do; each of these acts only on what it names, asks first, and shows
 * the saved result - nothing is ever accepted without the owner pressing one of them or a
 * topic's own Accept.
 */
export function BulkDecisionBar({
  projectId,
  topics,
  disabled,
}: {
  projectId: string;
  topics: readonly Topic[];
  disabled?: boolean;
}) {
  const decide = useDecideTopics(projectId);
  const [pending, setPending] = useState<BulkAction | null>(null);

  const needReview = topics.filter((topic) => topic.status === 'proposed').map((topic) => topic.id);
  const decided = topics.filter((topic) => topic.status !== 'proposed').map((topic) => topic.id);

  const actions: BulkAction[] = [
    {
      status: 'accepted',
      ids: needReview,
      button: `Accept all that need review (${needReview.length})`,
      title: `Accept ${pluralise(needReview.length, 'topic')}?`,
      done: 'accepted',
      icon: Check,
    },
    {
      status: 'rejected',
      ids: needReview,
      button: `Reject all that need review (${needReview.length})`,
      title: `Reject ${pluralise(needReview.length, 'topic')}?`,
      done: 'rejected',
      icon: X,
    },
    {
      status: 'proposed',
      ids: decided,
      button: `Send all decided topics back to review (${decided.length})`,
      title: `Send ${pluralise(decided.length, 'topic')} back to review?`,
      done: 'sent back to review',
      icon: RotateCcw,
    },
  ];

  const confirm = async () => {
    if (!pending) return;
    const action = pending;
    try {
      const saved = await decide.mutateAsync({ status: action.status, topic_ids: action.ids });
      toast.success(`${pluralise(saved.length, 'topic')} ${action.done}`);
      setPending(null);
    } catch (error) {
      const copy = describeError(error, { action: 'save those decisions' });
      toast.error(copy.title, { description: copy.message });
    }
  };

  const error = decide.isError
    ? describeError(decide.error, { action: 'save those decisions' })
    : null;

  return (
    <div className="space-y-3 rounded-lg border border-line bg-surface-sunken p-4">
      <p className="flex items-center gap-2 text-sm font-semibold text-ink-950">
        <ClipboardCheck className="size-4 text-brand-600" aria-hidden />
        Decide many at once
      </p>
      <div className="flex flex-wrap gap-2">
        {actions.map((action) => (
          <Button
            key={action.status + action.button}
            size="sm"
            variant="secondary"
            disabled={disabled || decide.isPending || action.ids.length === 0}
            onClick={() => {
              decide.reset();
              setPending(action);
            }}
            leadingIcon={<action.icon className="size-3.5" aria-hidden />}
          >
            {action.button}
          </Button>
        ))}
      </div>
      <p className="text-[13px] text-ink-500">
        These change only the topics they name. You can still change any topic one by one.
      </p>

      <Modal
        open={pending !== null}
        onClose={() => (decide.isPending ? undefined : setPending(null))}
        size="sm"
        title={pending?.title ?? ''}
        description="Your decisions are saved with the project, and you can change them later."
        footer={
          <>
            <Button
              variant="secondary"
              onClick={() => setPending(null)}
              disabled={decide.isPending}
            >
              Cancel
            </Button>
            <Button onClick={() => void confirm()} loading={decide.isPending}>
              Yes, save
            </Button>
          </>
        }
      >
        {error ? (
          <Alert tone="danger" title={error.title}>
            {error.message}
          </Alert>
        ) : (
          <p className="text-sm text-ink-600">
            {pending ? `${pluralise(pending.ids.length, 'topic')} will be ${pending.done}.` : null}
          </p>
        )}
      </Modal>
    </div>
  );
}
