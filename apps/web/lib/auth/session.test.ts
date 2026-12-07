import { describe, expect, it } from 'vitest';
import { shouldRetryQuery } from '@/app/providers';
import { ApiError, apiErrorFromResponse } from '@/lib/api/errors';
import { canonicalDevelopmentUrl } from '@/middleware';

/*
 * Session regressions that can be proven without a real sign-in (2026-10-28). The real browser
 * checks - sign in, sign out, refresh, reopen, an expired session - need the owner's own Clerk
 * account and are listed in docs/requirements-checklist-2026-10-28.md (R10).
 */

const error = (kind: ApiError['kind'], code: string | null = null) =>
  new ApiError({ kind, status: null, code, serverMessage: null, fieldErrors: [] });

function attempts(err: unknown): number {
  let count = 0;
  while (shouldRetryQuery(count, err)) count += 1;
  return count;
}

describe('No retry loops on an ended or refused session', () => {
  it('never retries a 401 from the API', () => {
    const unauthorised = apiErrorFromResponse(new Response(null, { status: 401 }), {
      detail: 'Not authenticated',
    });
    expect(unauthorised.kind).toBe('unauthorized');
    expect(attempts(unauthorised)).toBe(0);
  });

  it('never retries a 403 (not invited, account inactive, wrong role)', () => {
    for (const code of ['not_invited', 'account_inactive', 'forbidden']) {
      const refused = apiErrorFromResponse(new Response(null, { status: 403 }), {
        detail: { code, message: 'No.' },
      });
      expect(attempts(refused)).toBe(0);
    }
  });

  it('never retries when nobody is signed in (no request was sent)', () => {
    expect(attempts(error('unauthorized', 'signed_out'))).toBe(0);
  });

  it('retries Clerk being slow or offline, but only twice', () => {
    expect(attempts(error('network', 'auth_unavailable'))).toBe(2);
  });

  it('retries a timeout once and a server fault at most twice', () => {
    expect(attempts(error('timeout'))).toBe(1);
    expect(attempts(error('server'))).toBe(2);
    expect(attempts(new Error('anything else'))).toBe(2);
  });
});

describe('No redirect loop between development hosts', () => {
  it('redirects 127.0.0.1 once, and never again from where it lands', () => {
    const first = canonicalDevelopmentUrl(
      new URL('http://127.0.0.1:3000/projects/abc?tab=script'),
      'development',
    );
    expect(first?.toString()).toBe('http://localhost:3000/projects/abc?tab=script');
    expect(canonicalDevelopmentUrl(first as URL, 'development')).toBeNull();
  });
});
