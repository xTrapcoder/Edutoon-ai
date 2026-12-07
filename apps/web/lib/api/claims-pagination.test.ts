import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { claim, PROJECT_ID } from '@/test/fixtures';
import { API, server } from '@/test/server';
import { listClaimVerifications } from './endpoints';

const url = `${API}/v1/projects/${PROJECT_ID}/claim-verifications`;

describe('listClaimVerifications', () => {
  it('follows the cursor to the end, so a project with more than one page is not undercounted', async () => {
    const seen: (string | null)[] = [];
    server.use(
      http.get(url, ({ request }) => {
        const cursor = new URL(request.url).searchParams.get('cursor');
        seen.push(cursor);
        if (cursor === null) {
          return HttpResponse.json({
            items: [claim({ id: 'c1' }), claim({ id: 'c2' })],
            next_cursor: 'page-2',
          });
        }
        if (cursor === 'page-2') {
          return HttpResponse.json({
            items: [claim({ id: 'c3' }), claim({ id: 'c4' })],
            next_cursor: 'page-3',
          });
        }
        return HttpResponse.json({ items: [claim({ id: 'c5' })], next_cursor: null });
      }),
    );

    const claims = await listClaimVerifications(PROJECT_ID, 2);

    expect(claims.map((c) => c.id)).toEqual(['c1', 'c2', 'c3', 'c4', 'c5']);
    expect(seen).toEqual([null, 'page-2', 'page-3']);
  });

  it('makes one request when everything fits on one page', async () => {
    let calls = 0;
    server.use(
      http.get(url, () => {
        calls += 1;
        return HttpResponse.json({ items: [claim({ id: 'only' })], next_cursor: null });
      }),
    );

    expect((await listClaimVerifications(PROJECT_ID)).map((c) => c.id)).toEqual(['only']);
    expect(calls).toBe(1);
  });
});
