import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { renderWithClient } from '@/test/render';
import { API, server } from '@/test/server';
import { UsersView } from './users-view';

const me = (role: 'admin' | 'employee') =>
  http.get(`${API}/v1/auth/me`, () =>
    HttpResponse.json({ id: 'u1', email: 'admin@example.test', display_name: null, role }),
  );

const person = (id: string, email: string, role: 'admin' | 'employee') => ({
  id,
  email,
  display_name: null,
  role,
  status: 'active',
  has_signed_in: true,
  created_at: '2026-12-01T10:00:00Z',
});

const lists = [
  http.get(`${API}/v1/admin/users`, () =>
    HttpResponse.json({
      items: [
        person('u1', 'admin@example.test', 'admin'),
        person('u2', 'worker@example.test', 'employee'),
      ],
      next_cursor: null,
    }),
  ),
  http.get(`${API}/v1/admin/invitations`, () =>
    HttpResponse.json({ items: [], next_cursor: null }),
  ),
];

describe('The users page', () => {
  it('lets an administrator promote someone else, but not change their own access', async () => {
    let sent: unknown;
    server.use(
      me('admin'),
      ...lists,
      http.patch(`${API}/v1/admin/users/u2`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(person('u2', 'worker@example.test', 'admin'));
      }),
    );
    renderWithClient(<UsersView />);

    const promote = await screen.findByRole(
      'button',
      { name: 'Make administrator: worker@example.test' },
      { timeout: 5000 },
    );
    expect(screen.queryByRole('button', { name: /: admin@example\.test$/ })).toBeNull();
    await userEvent.click(promote);

    await waitFor(() => expect(sent).toEqual({ role: 'admin' }), { timeout: 5000 });
  });

  it('invites an employee by default and says whether an email was sent', async () => {
    let sent: unknown;
    server.use(
      me('admin'),
      ...lists,
      http.post(`${API}/v1/admin/invitations`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(
          {
            id: 'i1',
            email: 'new@example.test',
            display_name: null,
            role: 'employee',
            status: 'pending',
            expires_at: '2026-12-20T10:00:00Z',
            accepted_at: null,
            created_at: '2026-12-05T10:00:00Z',
            delivery: 'not_configured',
          },
          { status: 201 },
        );
      }),
    );
    renderWithClient(<UsersView />);

    await userEvent.type(
      await screen.findByLabelText('Email address', undefined, { timeout: 5000 }),
      'new@example.test',
    );
    await userEvent.click(screen.getByRole('button', { name: 'Invite' }));

    expect(await screen.findByText(/No email is sent/, undefined, { timeout: 5000 })).toBeVisible();
    expect(sent).toEqual({ email: 'new@example.test', role: 'employee' });
  });

  it('shows an employee nothing to manage', async () => {
    server.use(me('employee'));
    renderWithClient(<UsersView />);

    expect(
      await screen.findByText('Only an administrator can manage accounts.', undefined, {
        timeout: 5000,
      }),
    ).toBeVisible();
  });
});
