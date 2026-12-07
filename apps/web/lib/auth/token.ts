import { getToken } from '@clerk/nextjs';
import { ApiError } from '@/lib/api/errors';
import { getAnonymousToken } from './anonymous-session';
import { isAnonymousMode } from './mode';

/**
 * The signed-in user's session token, sent to the API as `Authorization: Bearer <token>`.
 *
 * The API verifies it against the Clerk instance named by `CLERK_ISSUER` / `CLERK_JWKS_URL`, and
 * needs an `email` claim on it (see "Clerk Local Setup" in `apps/api/README.md`). This is the one
 * place the front end reads a credential; nothing else touches Clerk's tokens.
 */

/** How long to wait before asking Clerk a second time when the first ask failed. */
export const TOKEN_RETRY_DELAY_MS = 600;

/**
 * Clerk's answer, or a thrown error when Clerk could not give one (still loading after its own
 * wait, or the browser is offline). `null` only when Clerk says nobody is signed in.
 *
 * Until 2026-10-27 any failure here was turned into `null`, so the request went out *without*
 * credentials and the API's 401 was shown as "Your session has ended" - to someone who was still
 * signed in, and only some of the time (whenever Clerk was slow to load). That is the intermittent
 * "sometimes signed out" this now prevents: a failure is retried once and then reported as what it
 * is.
 */
async function askClerk(): Promise<string | null> {
  try {
    return await getToken();
  } catch {
    await new Promise((resolve) => setTimeout(resolve, TOKEN_RETRY_DELAY_MS));
    return await getToken();
  }
}

/**
 * The token for a protected API request - never a request without one.
 *
 * - Signed in: the token.
 * - Clerk could not answer (loading too long, offline): an `ApiError` of kind `network`, which the
 *   pages show as "couldn't reach EduToon - try again" and which is safe to retry; nothing is sent.
 * - Nobody is signed in: an `ApiError` of kind `unauthorized` ("Your session has ended"); nothing
 *   is sent.
 */
export async function requireApiToken(): Promise<string> {
  // While sign-in is switched off (`./mode`) the credential is the visitor's own session.
  if (isAnonymousMode) return getAnonymousToken();
  let token: string | null;
  try {
    token = await askClerk();
  } catch {
    throw new ApiError({
      kind: 'network',
      status: null,
      code: 'auth_unavailable',
      serverMessage: null,
      fieldErrors: [],
    });
  }
  if (!token) {
    throw new ApiError({
      kind: 'unauthorized',
      status: null,
      code: 'signed_out',
      serverMessage: null,
      fieldErrors: [],
    });
  }
  return token;
}

/**
 * The token, or `null` when there is none for any reason - for the rare caller that can do
 * something useful without one. Protected API calls use {@link requireApiToken}.
 */
export async function getApiToken(): Promise<string | null> {
  try {
    return await requireApiToken();
  } catch {
    return null;
  }
}
