import { http, HttpResponse } from 'msw';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { API, server } from '@/test/server';

/*
 * The anonymous build (sign-in switched off). The mode is read when `lib/auth/mode` loads, so each
 * test loads fresh copies of the modules with the mode set.
 */

async function load() {
  vi.resetModules();
  vi.stubEnv('NEXT_PUBLIC_AUTH_MODE', 'anonymous');
  vi.stubEnv('NEXT_PUBLIC_API_BASE_URL', API);
  const session = await import('./anonymous-session');
  const token = await import('./token');
  const mode = await import('./mode');
  return { ...session, ...token, ...mode };
}

interface Calls {
  count: number;
  keys: string[];
}

const sessionRoute = (token: string, calls: Calls) =>
  http.post(`${API}/v1/auth/anonymous`, ({ request }) => {
    calls.count += 1;
    calls.keys.push(request.headers.get('idempotency-key') ?? '');
    return HttpResponse.json(
      { token, user: { id: 'u', email: 'x@anonymous.invalid', role: 'anonymous' } },
      { status: 201 },
    );
  });

beforeEach(() => window.localStorage.clear());
afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

describe('Anonymous mode', () => {
  it('is the default build, and `clerk` switches it off', async () => {
    vi.resetModules();
    vi.stubEnv('NEXT_PUBLIC_AUTH_MODE', '');
    expect((await import('./mode')).isAnonymousMode).toBe(true);
    vi.resetModules();
    vi.stubEnv('NEXT_PUBLIC_AUTH_MODE', 'clerk');
    expect((await import('./mode')).isAnonymousMode).toBe(false);
  });

  it('starts a session on first use, with an idempotency key, and keeps the token', async () => {
    const calls: Calls = { count: 0, keys: [] };
    server.use(sessionRoute('anon.first-token', calls));
    const { requireApiToken } = await load();

    expect(await requireApiToken()).toBe('anon.first-token');

    expect(calls.count).toBe(1);
    expect(calls.keys[0]).toMatch(/^[0-9a-f-]{36}$/);
    expect(window.localStorage.getItem('edutoon.anonymous-session')).toBe('anon.first-token');
  });

  it('asks only once when several requests start together, and reuses the stored token later', async () => {
    const calls: Calls = { count: 0, keys: [] };
    server.use(sessionRoute('anon.shared', calls));
    const { requireApiToken } = await load();

    const tokens = await Promise.all([requireApiToken(), requireApiToken(), requireApiToken()]);
    expect(tokens).toEqual(['anon.shared', 'anon.shared', 'anon.shared']);
    expect(await requireApiToken()).toBe('anon.shared');
    expect(calls.count).toBe(1);
  });

  it('picks up a session already kept by this browser without asking the API', async () => {
    window.localStorage.setItem('edutoon.anonymous-session', 'anon.kept');
    const calls: Calls = { count: 0, keys: [] };
    server.use(sessionRoute('anon.unused', calls));
    const { requireApiToken } = await load();

    expect(await requireApiToken()).toBe('anon.kept');
    expect(calls.count).toBe(0);
  });

  it('starts a new session after the old one is forgotten', async () => {
    const calls: Calls = { count: 0, keys: [] };
    server.use(sessionRoute('anon.second', calls));
    window.localStorage.setItem('edutoon.anonymous-session', 'anon.refused');
    const { requireApiToken, forgetAnonymousToken } = await load();

    forgetAnonymousToken();

    expect(await requireApiToken()).toBe('anon.second');
    expect(window.localStorage.getItem('edutoon.anonymous-session')).toBe('anon.second');
  });

  it('still works when the browser refuses storage', async () => {
    const calls: Calls = { count: 0, keys: [] };
    server.use(sessionRoute('anon.memory', calls));
    const getItem = vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('blocked');
    });
    const setItem = vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('blocked');
    });
    const { requireApiToken } = await load();

    expect(await requireApiToken()).toBe('anon.memory');
    expect(await requireApiToken()).toBe('anon.memory');
    expect(calls.count).toBe(1);
    getItem.mockRestore();
    setItem.mockRestore();
  });

  it('never asks Clerk for a token', async () => {
    server.use(sessionRoute('anon.no-clerk', { count: 0, keys: [] }));
    const { requireApiToken } = await load();
    const clerk = await import('@clerk/nextjs');
    const spy = vi.spyOn(clerk, 'getToken');

    await requireApiToken();

    expect(spy).not.toHaveBeenCalled();
  });

  it('says so plainly when the API is in sign-in mode (404), is unreachable, or is rate limited', async () => {
    const { requireApiToken } = await load();

    server.use(
      http.post(`${API}/v1/auth/anonymous`, () => new HttpResponse(null, { status: 404 })),
    );
    await expect(requireApiToken()).rejects.toMatchObject({
      kind: 'network',
      code: 'anonymous_session_refused',
      status: 404,
    });

    server.use(http.post(`${API}/v1/auth/anonymous`, () => HttpResponse.error()));
    await expect(requireApiToken()).rejects.toMatchObject({
      kind: 'network',
      code: 'anonymous_session_unreachable',
    });

    server.use(
      http.post(`${API}/v1/auth/anonymous`, () => new HttpResponse(null, { status: 429 })),
    );
    await expect(requireApiToken()).rejects.toMatchObject({ status: 429 });
    expect(window.localStorage.getItem('edutoon.anonymous-session')).toBeNull();
  });
});
