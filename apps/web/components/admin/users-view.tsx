'use client';

import { UserPlus, Users } from 'lucide-react';
import { useState, type SelectHTMLAttributes } from 'react';
import { toast } from 'sonner';
import type { InvitationCreated, Me, UserSummary } from '@edutoon/contracts';
import { Badge } from '@/components/ui/badge';
import { Button } from '@/components/ui/button';
import { Card, CardBody, CardHeader } from '@/components/ui/card';
import { Alert, ErrorState, Skeleton } from '@/components/ui/feedback';
import { Field, Input } from '@/components/ui/field';
import { PageHeader } from '@/components/ui/page-header';
import { describeError } from '@/lib/api/errors';
import {
  useInviteUser,
  useMe,
  usePendingInvitations,
  useRevokeInvitation,
  useUpdateUser,
  useUsers,
} from '@/lib/api/training-queries';
import { formatDateTime } from '@/lib/format';

type AssignableRole = UserSummary['role'];

const ROLE_LABEL: Record<AssignableRole, string> = {
  employee: 'Employee',
  admin: 'Administrator',
};

const DELIVERY: Record<InvitationCreated['delivery'], string> = {
  sent: 'The sign-in service was asked to email the invitation.',
  not_configured: 'No email is sent from this installation: tell the person to sign up.',
  failed: 'The email could not be sent. Revoke the invitation and try again, or tell the person.',
};

function Select({ className, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={`h-10 w-full rounded-md border border-line-strong bg-surface px-3 text-sm text-ink-900 focus:border-brand-500 ${className ?? ''}`}
      {...props}
    />
  );
}

function MutationError({ error, action }: { error: unknown; action: string }) {
  if (!error) return null;
  const copy = describeError(error, { action });
  return (
    <Alert tone="danger" title={copy.title}>
      {copy.message}
    </Alert>
  );
}

function InviteCard() {
  const invite = useInviteUser();
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<AssignableRole>('employee');
  const [delivery, setDelivery] = useState<InvitationCreated['delivery'] | null>(null);

  return (
    <Card>
      <CardHeader
        title="Invite someone"
        description="Only invited people can use EduToon. Use their company email address."
        icon={<UserPlus className="size-4" aria-hidden />}
      />
      <CardBody className="space-y-4">
        <form
          className="flex flex-wrap items-end gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            invite.mutate(
              { email: email.trim(), role },
              {
                onSuccess: (created) => {
                  toast.success('Invitation recorded');
                  setDelivery(created.delivery);
                  setEmail('');
                  setRole('employee');
                },
              },
            );
          }}
        >
          <Field label="Email address" className="min-w-64 flex-1">
            {(control) => (
              <Input
                {...control}
                type="email"
                value={email}
                placeholder="name@company.com"
                onChange={(event) => setEmail(event.target.value)}
              />
            )}
          </Field>
          <Field label="Role" className="w-48">
            {(control) => (
              <Select
                {...control}
                value={role}
                onChange={(event) => setRole(event.target.value as AssignableRole)}
              >
                <option value="employee">Employee</option>
                <option value="admin">Administrator</option>
              </Select>
            )}
          </Field>
          <Button type="submit" loading={invite.isPending} disabled={!email.includes('@')}>
            Invite
          </Button>
        </form>
        <p className="text-[13px] text-ink-500">
          Employees make their own videos and take training. Administrators can also manage people
          and courses.
        </p>
        {delivery ? <Alert tone="info">{DELIVERY[delivery]}</Alert> : null}
        <MutationError error={invite.error} action="send the invitation" />
      </CardBody>
    </Card>
  );
}

function PendingInvitationsCard() {
  const invitations = usePendingInvitations();
  const revoke = useRevokeInvitation();

  return (
    <Card>
      <CardHeader title="Waiting to sign up" description="Invitations not yet used." />
      <CardBody className="space-y-4">
        {invitations.isPending ? (
          <Skeleton className="h-16 w-full" />
        ) : invitations.isError ? (
          <ErrorState
            error={invitations.error}
            action="load the invitations"
            onRetry={() => void invitations.refetch()}
            retrying={invitations.isRefetching}
          />
        ) : invitations.data.length === 0 ? (
          <p className="text-sm text-ink-500">No invitations are waiting.</p>
        ) : (
          <ul className="divide-y divide-line" aria-label="Pending invitations">
            {invitations.data.map((invitation) => (
              <li key={invitation.id} className="flex flex-wrap items-center gap-3 py-2.5">
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-semibold text-ink-950">{invitation.email}</p>
                  <p className="text-[13px] text-ink-500">
                    {ROLE_LABEL[invitation.role]} · expires {formatDateTime(invitation.expires_at)}
                  </p>
                </div>
                <Button
                  size="sm"
                  variant="secondary"
                  loading={revoke.isPending && revoke.variables === invitation.id}
                  onClick={() => revoke.mutate(invitation.id)}
                >
                  Revoke
                </Button>
              </li>
            ))}
          </ul>
        )}
        <MutationError error={revoke.error} action="revoke the invitation" />
      </CardBody>
    </Card>
  );
}

function PeopleCard({ me }: { me: Me | undefined }) {
  const users = useUsers();
  const update = useUpdateUser();

  return (
    <Card>
      <CardHeader
        title="People"
        description="A change applies from the person's next request."
        icon={<Users className="size-4" aria-hidden />}
      />
      <CardBody className="space-y-4">
        {users.isPending ? (
          <Skeleton className="h-24 w-full" />
        ) : users.isError ? (
          <ErrorState
            error={users.error}
            action="load the people"
            onRetry={() => void users.refetch()}
            retrying={users.isRefetching}
          />
        ) : (
          <ul className="divide-y divide-line" aria-label="People">
            {users.data.map((user) => {
              const own = user.id === me?.id;
              const busy = update.isPending && update.variables?.userId === user.id;
              const name = user.display_name ?? user.email;
              return (
                <li key={user.id} className="flex flex-wrap items-center gap-3 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-semibold text-ink-950">
                      {name}
                      {own ? <span className="ml-2 font-normal text-ink-500">(you)</span> : null}
                    </p>
                    {user.display_name ? (
                      <p className="text-[13px] text-ink-500">{user.email}</p>
                    ) : null}
                  </div>
                  <Badge tone={user.role === 'admin' ? 'warning' : 'neutral'}>
                    {ROLE_LABEL[user.role]}
                  </Badge>
                  <Badge tone={user.status === 'active' ? 'success' : 'neutral'} dot>
                    {user.status === 'active' ? 'Active' : 'Suspended'}
                  </Badge>
                  {/* Nobody changes their own access here, so no one locks themselves out. */}
                  {own || user.status === 'deleted' ? null : (
                    <>
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={busy}
                        aria-label={`${user.role === 'admin' ? 'Make employee' : 'Make administrator'}: ${name}`}
                        onClick={() =>
                          update.mutate({
                            userId: user.id,
                            role: user.role === 'admin' ? 'employee' : 'admin',
                          })
                        }
                      >
                        {user.role === 'admin' ? 'Make employee' : 'Make administrator'}
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={busy}
                        aria-label={`${user.status === 'active' ? 'Suspend' : 'Reactivate'}: ${name}`}
                        onClick={() =>
                          update.mutate({
                            userId: user.id,
                            status: user.status === 'active' ? 'suspended' : 'active',
                          })
                        }
                      >
                        {user.status === 'active' ? 'Suspend' : 'Reactivate'}
                      </Button>
                    </>
                  )}
                </li>
              );
            })}
          </ul>
        )}
        <MutationError error={update.error} action="change this account" />
      </CardBody>
    </Card>
  );
}

/** Accounts and invitations. The API allows these calls to administrators only. */
export function UsersView() {
  const me = useMe();
  if (me.isPending) return <Skeleton className="h-64 w-full" />;
  if (me.data?.role !== 'admin') {
    return (
      <Alert tone="warning" title="For administrators">
        Only an administrator can manage accounts.
      </Alert>
    );
  }
  return (
    <div className="space-y-6">
      <PageHeader title="Users" description="Who can use EduToon, and what they can do." />
      <InviteCard />
      <PendingInvitationsCard />
      <PeopleCard me={me.data} />
    </div>
  );
}
