'use client';

import { toast } from 'sonner';
import type { Project } from '@edutoon/contracts';
import { Button } from '@/components/ui/button';
import { Alert } from '@/components/ui/feedback';
import { describeError } from '@/lib/api/errors';
import { useUpdateProject } from '@/lib/api/queries';
import { formatClock, MAX_SUPPORTED_DURATION_MS } from '@/lib/generation-settings';

/**
 * A project saved with a target above today's maximum (a 30-minute one from before 2026-10-27, say)
 * keeps that target: nothing is shortened behind the owner's back. Until it is changed, a script
 * cannot be written or a video rendered, and this says so - with the one change that fixes it.
 */
export function TargetOverLimitNotice({ project }: { project: Project }) {
  const update = useUpdateProject(project.id);
  if (project.target_duration_ms <= MAX_SUPPORTED_DURATION_MS) return null;

  const copy = update.isError
    ? describeError(update.error, { action: 'change the target' })
    : null;
  return (
    <Alert
      tone="warning"
      title={`This project's target of ${formatClock(project.target_duration_ms)} is longer than the ${formatClock(MAX_SUPPORTED_DURATION_MS)} maximum`}
      action={
        <Button
          size="sm"
          loading={update.isPending}
          onClick={() =>
            update.mutate(
              { target_duration_ms: MAX_SUPPORTED_DURATION_MS },
              {
                onSuccess: () =>
                  toast.success(`Target set to ${formatClock(MAX_SUPPORTED_DURATION_MS)}`),
              },
            )
          }
        >
          Set the target to {formatClock(MAX_SUPPORTED_DURATION_MS)}
        </Button>
      }
    >
      It was saved before videos were limited to {formatClock(MAX_SUPPORTED_DURATION_MS)}. A
      script cannot be written and a video cannot be rendered until the target is{' '}
      {formatClock(MAX_SUPPORTED_DURATION_MS)} or less. Your existing scripts and videos are kept.
      {copy ? <span className="mt-1 block text-danger-700">{copy.message}</span> : null}
    </Alert>
  );
}
