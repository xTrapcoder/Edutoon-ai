import { http, HttpResponse } from 'msw';
import { afterEach, describe, expect, it, vi } from 'vitest';
import * as clerk from '@clerk/nextjs';
import { getProject } from '@/lib/api/endpoints';
import { ApiError, describeError } from '@/lib/api/errors';
import { PROJECT_ID, project } from '@/test/fixtures';
import { API, server } from '@/test/server';
import { requireApiToken } from './token';

const getToken = vi.spyOn(clerk, 'getToken');

afterEach(() => {
  getToken.mockReset();
  getToken.mockImplementation(async () => 'test-token');
});

/** Records whether the API was asked at all, and with which credentials. */
function recordProjectRequests() {
  const seen: (string | null)[] = [];
  server.use(
    http.get(`${API}/v1/projects/${PROJECT_ID}`, ({ request }) => {
      seen.push(request.headers.get('authorization'));
      return HttpResponse.json(project());
    }),
  );
  return seen;
}

describe('Credentials on every protected request', () => {
  it('sends the signed-in user token', async () => {
    getToken.mockResolvedValue('real-token');
    const seen = recordProjectRequests();

    await getProject(PROJECT_ID);

    expect(seen).toEqual(['Bearer real-token']);
  });

  it('asks Clerk again when it was slow, instead of sending a request without credentials', async () => {
    getToken.mockRejectedValueOnce(new Error('clerk_runtime_load_timeout'));
    getToken.mockResolvedValueOnce('late-token');
    const seen = recordProjectRequests();

    await getProject(PROJECT_ID);

    expect(seen).toEqual(['Bearer late-token']);
  });

  it('never sends the request when Clerk cannot answer, and says to try again - not "session ended"', async () => {
    getToken.mockRejectedValue(new Error('clerk_offline'));
    const seen = recordProjectRequests();

    const failure = await getProject(PROJECT_ID).catch((error: unknown) => error);

    expect(seen).toEqual([]);
    expect(failure).toBeInstanceOf(ApiError);
    expect((failure as ApiError).kind).toBe('network');
    expect((failure as ApiError).retryable).toBe(true);
    expect(describeError(failure).title).not.toMatch(/session has ended/i);
  });

  it('never sends the request when nobody is signed in, and says the session has ended', async () => {
    getToken.mockResolvedValue(null);
    const seen = recordProjectRequests();

    const failure = await getProject(PROJECT_ID).catch((error: unknown) => error);

    expect(seen).toEqual([]);
    expect((failure as ApiError).kind).toBe('unauthorized');
    expect(describeError(failure).title).toBe('Your session has ended');
  });

  it('gives a direct caller the same guarantee', async () => {
    getToken.mockResolvedValue(null);
    await expect(requireApiToken()).rejects.toMatchObject({ kind: 'unauthorized' });
  });
});
