import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { Topic } from '@edutoon/contracts';
import { http, HttpResponse } from 'msw';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { job, PROJECT_ID, source, topic } from '@/test/fixtures';
import { renderProjectPage, serveProject } from '@/test/render';
import { API, server } from '@/test/server';
import { TopicsPage } from './topics-view';

const toastMock = vi.hoisted(() => ({
  success: vi.fn(),
  error: vi.fn(),
  info: vi.fn(),
}));
vi.mock('sonner', () => ({ toast: toastMock, Toaster: () => null }));

const base = `${API}/v1/projects/${PROJECT_ID}`;
const FIRST = topic({ id: 'topic-1', title: 'Network models', status: 'proposed', position: 0 });
const SECOND = topic({ id: 'topic-2', title: 'Routing basics', status: 'accepted', position: 1 });

/** An API that remembers decisions, so "after a reload" means something. */
function serveStatefulTopics(options: { delayMs?: number; failWith?: number } = {}) {
  const stored = new Map<string, Topic>([FIRST, SECOND].map((item) => [item.id, item]));
  const patches: { id: string; body: unknown; key: string | null }[] = [];
  serveProject({ sources: [source()], jobs: [job()] });
  server.use(
    http.get(`${base}/topics`, () => HttpResponse.json({ items: [...stored.values()] })),
    http.patch(`${base}/topics/:topicId`, async ({ request, params }) => {
      const id = String(params.topicId);
      const body = (await request.json()) as { status: Topic['status'] };
      patches.push({ id, body, key: request.headers.get('idempotency-key') });
      if (options.delayMs) await new Promise((resolve) => setTimeout(resolve, options.delayMs));
      if (options.failWith) {
        return HttpResponse.json(
          { error: { code: 'server_error', message: 'Internal error' } },
          { status: options.failWith },
        );
      }
      const current = stored.get(id);
      if (!current) {
        return HttpResponse.json(
          { error: { code: 'not_found', message: 'Project topic not found.' } },
          { status: 404 },
        );
      }
      const next = { ...current, status: body.status };
      stored.set(id, next);
      return HttpResponse.json(next);
    }),
  );
  return { stored, patches };
}

const decision = (name: 'Accept' | 'Needs review' | 'Reject') =>
  screen.getByRole('button', { name });

async function selectTopic(title: string) {
  const list = await screen.findByRole('tree').catch(() => null);
  const scope = list ?? document.body;
  const entry = within(scope as HTMLElement).getAllByText(title)[0]!;
  await userEvent.click(entry);
}

describe('Topic decisions: Accept / Needs review / Reject', () => {
  beforeEach(() => {
    toastMock.success.mockReset();
    toastMock.error.mockReset();
    toastMock.info.mockReset();
  });

  it('selects the topic that was clicked and shows its own decision', async () => {
    serveStatefulTopics();
    renderProjectPage(<TopicsPage />, 'topics');

    // The first topic is selected on arrival; the second shows once it is chosen.
    expect(await screen.findByRole('heading', { name: 'Network models' })).toBeInTheDocument();
    expect(decision('Needs review')).toHaveAttribute('aria-pressed', 'true');

    await selectTopic('Routing basics');
    expect(await screen.findByRole('heading', { name: 'Routing basics' })).toBeInTheDocument();
    expect(decision('Accept')).toHaveAttribute('aria-pressed', 'true');
  });

  it('accepts a topic: sends status accepted, shows it, and says it was saved', async () => {
    const { stored, patches } = serveStatefulTopics();
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Network models' });

    await userEvent.click(decision('Accept'));

    await waitFor(() => expect(decision('Accept')).toHaveAttribute('aria-pressed', 'true'));
    await waitFor(() =>
      expect(toastMock.success).toHaveBeenCalledWith('Topic accepted', expect.anything()),
    );
    expect(patches).toHaveLength(1);
    expect(patches[0]).toMatchObject({ id: 'topic-1', body: { status: 'accepted' } });
    expect(patches[0]!.key).toBeTruthy();
    expect(stored.get('topic-1')!.status).toBe('accepted');
    expect(toastMock.error).not.toHaveBeenCalled();
  });

  it('rejects a topic and keeps it in the list', async () => {
    const { stored } = serveStatefulTopics();
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Network models' });

    await userEvent.click(decision('Reject'));

    await waitFor(() => expect(decision('Reject')).toHaveAttribute('aria-pressed', 'true'));
    expect(stored.get('topic-1')!.status).toBe('rejected');
    expect(screen.getAllByText('Network models').length).toBeGreaterThan(0);
    await waitFor(() =>
      expect(toastMock.success).toHaveBeenCalledWith('Topic rejected', expect.anything()),
    );
  });

  it('moves an accepted topic back to Needs review, and changes a decision later', async () => {
    const { stored, patches } = serveStatefulTopics();
    renderProjectPage(<TopicsPage />, 'topics');
    await selectTopic('Routing basics');
    await screen.findByRole('heading', { name: 'Routing basics' });

    await userEvent.click(decision('Needs review'));
    await waitFor(() => expect(stored.get('topic-2')!.status).toBe('proposed'));
    await waitFor(() => expect(decision('Needs review')).not.toBeDisabled());

    await userEvent.click(decision('Reject'));
    await waitFor(() => expect(stored.get('topic-2')!.status).toBe('rejected'));
    await waitFor(() => expect(decision('Reject')).not.toBeDisabled());

    await userEvent.click(decision('Accept'));
    await waitFor(() => expect(stored.get('topic-2')!.status).toBe('accepted'));

    expect(patches.map((patch) => patch.body)).toEqual([
      { status: 'proposed' },
      { status: 'rejected' },
      { status: 'accepted' },
    ]);
    // Each distinct decision is its own request, never a replay of the previous one.
    expect(new Set(patches.map((patch) => patch.key)).size).toBe(3);
  });

  it('does not send anything when the chosen decision is already the topic’s', async () => {
    const { patches } = serveStatefulTopics();
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Network models' });

    await userEvent.click(decision('Needs review'));

    expect(patches).toHaveLength(0);
    expect(toastMock.success).not.toHaveBeenCalled();
    // The click is acknowledged: a keyword topic starts accepted, and Accept must not look dead.
    expect(toastMock.info).toHaveBeenCalledWith(
      'This topic already needs review',
      expect.anything(),
    );
  });

  it('keeps the decision after a reload, because it came back from the server', async () => {
    const { stored } = serveStatefulTopics();
    const first = renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Network models' });
    await userEvent.click(decision('Accept'));
    await waitFor(() => expect(stored.get('topic-1')!.status).toBe('accepted'));
    first.unmount();

    // A new page load: a fresh query cache, nothing remembered by the browser.
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Network models' });
    expect(decision('Accept')).toHaveAttribute('aria-pressed', 'true');
  });

  it('shows a loading state, disables the three buttons and sends one request for a double click', async () => {
    const { patches } = serveStatefulTopics({ delayMs: 300 });
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Network models' });

    await userEvent.dblClick(decision('Accept'));

    await waitFor(() => expect(decision('Accept')).toBeDisabled());
    expect(decision('Needs review')).toBeDisabled();
    expect(decision('Reject')).toBeDisabled();
    expect(screen.getByRole('group', { name: /your decision/i })).toHaveAttribute(
      'aria-busy',
      'true',
    );

    await waitFor(() => expect(decision('Accept')).not.toBeDisabled(), { timeout: 3000 });
    expect(patches).toHaveLength(1);
  });

  it('on an API failure: reverts, reports the failure, and never says it was saved', async () => {
    serveStatefulTopics({ failWith: 500 });
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Network models' });

    await userEvent.click(decision('Accept'));

    await waitFor(() => expect(toastMock.error).toHaveBeenCalled());
    expect(toastMock.success).not.toHaveBeenCalled();
    await waitFor(() => expect(decision('Needs review')).toHaveAttribute('aria-pressed', 'true'));
    expect(decision('Accept')).toHaveAttribute('aria-pressed', 'false');
    expect(decision('Accept')).not.toBeDisabled();
  });

  it('on a topic that no longer exists (404): reports it and does not claim success', async () => {
    const { stored } = serveStatefulTopics();
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Network models' });
    stored.delete('topic-1'); // removed by someone else after this page loaded

    await userEvent.click(decision('Accept'));

    await waitFor(() => expect(toastMock.error).toHaveBeenCalled());
    expect(toastMock.success).not.toHaveBeenCalled();
  });
});
