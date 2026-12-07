'use client';

import { toast } from 'sonner';
import type { Project } from '@edutoon/contracts';
import { Button } from '@/components/ui/button';
import { Alert } from '@/components/ui/feedback';
import { describeError } from '@/lib/api/errors';
import { useDurationRange, useUpdateProject } from '@/lib/api/queries';
import { formatClock } from '@/lib/generation-settings';

/**
 * A project saved with a target above today's maximum (a 30-minute one from before 2026-10-27, say)
 * keeps that target: nothing is shortened behind the owner's back. Until it is changed, a script
 * cannot be written or a video rendered, and this says so - with the one change that fixes it.
 */
export function TargetOverLimitNotice({ project }: { project: Project }) {
  const update = useUpdateProject(project.id);
  const { maxMs } = useDurationRange();
  if (project.target_duration_ms <= maxMs) return null;

  const copy = update.isError ? describeError(update.error, { action: 'change the target' }) : null;
  return (
    <Alert
      tone="warning"
      title={`This project's target of ${formatClock(project.target_duration_ms)} is longer than the ${formatClock(maxMs)} maximum`}
      action={
        <Button
          size="sm"
          loading={update.isPending}
          onClick={() =>
            update.mutate(
              { target_duration_ms: maxMs },
              {
                onSuccess: () => toast.success(`Target set to ${formatClock(maxMs)}`),
              },
            )
          }
        >
          Set the target to {formatClock(maxMs)}
        </Button>
      }
    >
      It was saved before videos were limited to {formatClock(maxMs)}. A script cannot be written
      and a video cannot be rendered until the target is {formatClock(maxMs)} or less. Your existing
      scripts and videos are kept.
      {copy ? <span className="mt-1 block text-danger-700">{copy.message}</span> : null}
    </Alert>
  );
}
