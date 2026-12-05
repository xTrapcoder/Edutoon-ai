import { ApiError } from '@/lib/api/errors';

/**
 * The visitor's private session while sign-in is switched off (`lib/auth/mode.ts`).
 *
 * The first protected request asks the API for a session (`POST /v1/auth/anonymous`) and keeps the
 * token in this browser's local storage; it is sent where a Clerk token would be. Whoever holds the
 * token owns the projects made with it, so clearing the browser's site data (or using another
 * browser) starts a new, empty session - there is no account to recover one from.
 */

const STORAGE_KEY = 'edutoon.anonymous-session';

// A browser that refuses storage (private windows, blocked site data) still gets a working session
// for as long as the page lives.
let memoryToken: string | null = null;
let starting: Promise<string> | null = null;

function apiBase(): string {
  return (process.env.NEXT_PUBLIC_API_BASE_URL ?? 'http://localhost:8000').replace(/\/+$/, '');
}

function readStored(): string | null {
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeStored(token: string | null): void {
  try {
    if (token === null) window.localStorage.removeItem(STORAGE_KEY);
    else window.localStorage.setItem(STORAGE_KEY, token);
  } catch {
    // Without storage the in-memory copy below is all there is.
  }
}

const unavailable = (status: number | null, code: string) =>
  new ApiError({ kind: 'network', status, code, serverMessage: null, fieldErrors: [] });

async function startSession(): Promise<string> {
  let response: Response;
  try {
    response = await fetch(`${apiBase()}/v1/auth/anonymous`, {
      method: 'POST',
      headers: { 'Idempotency-Key': globalThis.crypto.randomUUID() },
    });
  } catch {
    throw unavailable(null, 'anonymous_session_unreachable');
  }
  if (response.status === 429) {
    throw new ApiError({
      kind: 'unknown',
      status: 429,
      code: 'too_many_requests',
      serverMessage: null,
      fieldErrors: [],
    });
  }
  // 404: the API is in sign-in mode, i.e. the two halves are configured differently.
  if (!response.ok) throw unavailable(response.status, 'anonymous_session_refused');
  const body = (await response.json()) as { token?: string };
  if (!body.token) throw unavailable(response.status, 'anonymous_session_malformed');
  return body.token;
}

/** The visitor's token, creating the session the first time. One request at a time. */
export async function getAnonymousToken(): Promise<string> {
  const existing = memoryToken ?? readStored();
  if (existing) {
    memoryToken = existing;
    return existing;
  }
  starting ??= startSession()
    .then((token) => {
      memoryToken = token;
      writeStored(token);
      return token;
    })
    .finally(() => {
      starting = null;
    });
  return starting;
}

/** Forget the session (the API no longer accepts it); the next request starts a new one. */
export function forgetAnonymousToken(): void {
  memoryToken = null;
  writeStored(null);
}
