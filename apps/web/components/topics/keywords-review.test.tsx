import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { Topic } from '@edutoon/contracts';
import { http, HttpResponse } from 'msw';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { job, PROJECT_ID, project, topic } from '@/test/fixtures';
import { renderProjectPage, serveProject } from '@/test/render';
import { API, server } from '@/test/server';
import { TopicsPage } from './topics-view';

const toastMock = vi.hoisted(() => ({ success: vi.fn(), error: vi.fn(), info: vi.fn() }));
vi.mock('sonner', () => ({ toast: toastMock, Toaster: () => null }));

const base = `${API}/v1/projects/${PROJECT_ID}`;
const keywords = project({ source_type: 'topic' });

const own = (id: string, title: string, status: Topic['status'], position: number) =>
  topic({ id, title, status, position, origin: 'user', keywords: [] });

/**
 * A keywords-only project's API: it remembers every decision (one at a time and in bulk), so
 * "after a reload" and "the saved response" mean something.
 */
function serveKeywordProject(initial: Topic[]) {
  const stored = new Map<string, Topic>(initial.map((item) => [item.id, item]));
  const patches: { id: string; status: string }[] = [];
  const bulk: { status: string; ids: string[] }[] = [];
  serveProject({ project: keywords, jobs: [job({ kind: 'extract_topics', status: 'succeeded' })] });
  server.use(
    http.get(`${base}/topics`, () => HttpResponse.json({ items: [...stored.values()] })),
    http.patch(`${base}/topics/:topicId`, async ({ request, params }) => {
      const id = String(params.topicId);
      const body = (await request.json()) as { status: Topic['status'] };
      patches.push({ id, status: body.status });
      const next = { ...stored.get(id)!, status: body.status };
      stored.set(id, next);
      return HttpResponse.json(next);
    }),
    http.post(`${base}/topics/decisions`, async ({ request }) => {
      const body = (await request.json()) as { status: Topic['status']; topic_ids: string[] };
      bulk.push({ status: body.status, ids: body.topic_ids });
      for (const id of body.topic_ids) {
        stored.set(id, { ...stored.get(id)!, status: body.status });
      }
      return HttpResponse.json({ items: body.topic_ids.map((id) => stored.get(id)!) });
    }),
  );
  return { stored, patches, bulk };
}

const tile = (name: 'total' | 'accepted' | 'toReview' | 'rejected') =>
  screen.getByTestId(`count-${name}`);
const numbers = () => ({
  total: within(tile('total')).getByText(/^\d+$/).textContent,
  accepted: within(tile('accepted')).getByText(/^\d+$/).textContent,
  needsReview: within(tile('toReview')).getByText(/^\d+$/).textContent,
  rejected: within(tile('rejected')).getByText(/^\d+$/).textContent,
});
const decision = (name: 'Accept' | 'Needs review' | 'Reject') =>
  screen.getByRole('button', { name });

const FOUR = () => [
  own('t1', 'Linear regression', 'proposed', 0),
  own('t2', 'Neural networks', 'proposed', 1),
  own('t3', 'Pandas', 'proposed', 2),
  own('t4', 'Gradient descent', 'proposed', 3),
];

describe('Keywords-only topic review', () => {
  beforeEach(() => {
    toastMock.success.mockReset();
    toastMock.error.mockReset();
    toastMock.info.mockReset();
  });

  it('starts with every keyword needing review: nothing is silently accepted', async () => {
    serveKeywordProject(FOUR());
    renderProjectPage(<TopicsPage />, 'topics');

    await screen.findByRole('heading', { name: 'Review your topics' });
    expect(numbers()).toEqual({ total: '4', accepted: '0', needsReview: '4', rejected: '0' });
    expect(decision('Needs review')).toHaveAttribute('aria-pressed', 'true');
    expect(decision('Accept')).toHaveAttribute('aria-pressed', 'false');
    expect(screen.getByText('Review every topic before you continue')).toBeInTheDocument();
  });

  it('blocks claims and proceeding until every topic has a decision', async () => {
    serveKeywordProject(FOUR());
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Review your topics' });

    expect(screen.getByRole('button', { name: /extract & verify claims/i })).toBeDisabled();
    expect(screen.getByText(/4 topics still need your decision/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /proceed to script/i })).toBeDisabled();
    expect(screen.queryByRole('link', { name: /proceed to script/i })).not.toBeInTheDocument();
  });

  it('counts follow each decision, and a half-finished review still blocks', async () => {
    const { stored } = serveKeywordProject(FOUR());
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Review your topics' });

    await userEvent.click(decision('Accept'));
    await waitFor(() => expect(stored.get('t1')!.status).toBe('accepted'));
    await waitFor(() =>
      expect(numbers()).toEqual({ total: '4', accepted: '1', needsReview: '3', rejected: '0' }),
    );
    expect(screen.getByRole('button', { name: /proceed to script/i })).toBeDisabled();

    await userEvent.click(decision('Reject'));
    await waitFor(() => expect(stored.get('t1')!.status).toBe('rejected'));
    await waitFor(() =>
      expect(numbers()).toEqual({ total: '4', accepted: '0', needsReview: '3', rejected: '1' }),
    );
  });

  it('accepts everything that needs review in one saved request, after asking', async () => {
    const { stored, bulk } = serveKeywordProject(FOUR());
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Review your topics' });

    await userEvent.click(
      screen.getByRole('button', { name: /accept all that need review \(4\)/i }),
    );
    // Nothing is sent until the owner confirms.
    expect(bulk).toHaveLength(0);
    expect(await screen.findByText('Accept 4 topics?')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: /yes, save/i }));

    await waitFor(() => expect(bulk).toHaveLength(1));
    expect(bulk[0]).toEqual({ status: 'accepted', ids: ['t1', 't2', 't3', 't4'] });
    expect([...stored.values()].every((item) => item.status === 'accepted')).toBe(true);
    await waitFor(() =>
      expect(numbers()).toEqual({ total: '4', accepted: '4', needsReview: '0', rejected: '0' }),
    );
    expect(toastMock.success).toHaveBeenCalledWith('4 topics accepted');
    expect(screen.getByText('Review complete')).toBeInTheDocument();
  });

  it('cancelling the confirmation changes nothing', async () => {
    const { bulk } = serveKeywordProject(FOUR());
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Review your topics' });

    await userEvent.click(screen.getByRole('button', { name: /reject all that need review/i }));
    await userEvent.click(await screen.findByRole('button', { name: /cancel/i }));

    expect(bulk).toHaveLength(0);
    expect(numbers().needsReview).toBe('4');
  });

  it('a bulk action names only the topics it applies to', async () => {
    const { bulk } = serveKeywordProject([
      own('t1', 'Linear regression', 'accepted', 0),
      own('t2', 'Neural networks', 'rejected', 1),
      own('t3', 'Pandas', 'proposed', 2),
    ]);
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Review your topics' });

    await userEvent.click(
      screen.getByRole('button', { name: /reject all that need review \(1\)/i }),
    );
    await userEvent.click(await screen.findByRole('button', { name: /yes, save/i }));

    await waitFor(() => expect(bulk).toHaveLength(1));
    expect(bulk[0]).toEqual({ status: 'rejected', ids: ['t3'] });
  });

  it('opens the way on once every topic is decided and one is accepted', async () => {
    serveKeywordProject([
      own('t1', 'Linear regression', 'accepted', 0),
      own('t2', 'Neural networks', 'rejected', 1),
    ]);
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Review your topics' });

    expect(numbers()).toEqual({ total: '2', accepted: '1', needsReview: '0', rejected: '1' });
    expect(screen.getByRole('link', { name: /proceed to script/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /extract & verify claims/i })).not.toBeDisabled();
  });

  it('does not let a review of only rejections continue', async () => {
    serveKeywordProject([own('t1', 'Linear regression', 'rejected', 0)]);
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Review your topics' });

    expect(screen.getByText('No topic is accepted')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /proceed to script/i })).toBeDisabled();
  });

  it('shows the saved decisions again after a reload', async () => {
    serveKeywordProject(FOUR());
    const first = renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Review your topics' });
    await userEvent.click(screen.getByRole('button', { name: /accept all that need review/i }));
    await userEvent.click(await screen.findByRole('button', { name: /yes, save/i }));
    await waitFor(() => expect(numbers().accepted).toBe('4'));
    first.unmount();

    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Review your topics' });
    expect(numbers()).toEqual({ total: '4', accepted: '4', needsReview: '0', rejected: '0' });
  });

  it('can send decided topics back to review later', async () => {
    const { bulk } = serveKeywordProject([
      own('t1', 'Linear regression', 'accepted', 0),
      own('t2', 'Neural networks', 'accepted', 1),
    ]);
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Review your topics' });

    await userEvent.click(
      screen.getByRole('button', { name: /send all decided topics back to review \(2\)/i }),
    );
    await userEvent.click(await screen.findByRole('button', { name: /yes, save/i }));

    await waitFor(() => expect(bulk[0]).toEqual({ status: 'proposed', ids: ['t1', 't2'] }));
    await waitFor(() => expect(numbers().needsReview).toBe('2'));
    expect(screen.getByRole('button', { name: /proceed to script/i })).toBeDisabled();
  });

  it('reports a failed bulk save and does not claim it worked', async () => {
    serveKeywordProject(FOUR());
    server.use(
      http.post(`${base}/topics/decisions`, () =>
        HttpResponse.json({ error: { code: 'server_error', message: 'Boom' } }, { status: 500 }),
      ),
    );
    renderProjectPage(<TopicsPage />, 'topics');
    await screen.findByRole('heading', { name: 'Review your topics' });

    await userEvent.click(screen.getByRole('button', { name: /accept all that need review/i }));
    await userEvent.click(await screen.findByRole('button', { name: /yes, save/i }));

    await waitFor(() => expect(toastMock.error).toHaveBeenCalled());
    expect(toastMock.success).not.toHaveBeenCalled();
    expect(numbers().needsReview).toBe('4');
  });
});
