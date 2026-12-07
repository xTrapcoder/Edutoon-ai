/**
 * Startup check for `dev.mjs --real-api`: is the API this QA web app is about to call really the QA
 * API, and will it accept this web origin? Development only.
 *
 * Why it exists (2026-11-03): the QA web app sends a fixed stand-in token. A normal API (Clerk
 * verification) answers it with 401, and answers a browser from a different origin with a blocked CORS
 * preflight; either way every page shows "We couldn't reach EduToon" and nothing can be saved, with no
 * hint of why. Checking once, before the dev server starts, turns that into one clear message.
 */

export const QA_TOKEN = 'ui-qa-token';
export const QA_EMAIL = 'ui-qa@example.test';

/**
 * Returns `{ ok: true }` or `{ ok: false, message }`. `fetchImpl` is injectable for tests.
 */
export async function checkQaApi({ apiUrl, webOrigin, fetchImpl = fetch }) {
  const fail = (message) => ({ ok: false, message });
  let me;
  try {
    me = await fetchImpl(`${apiUrl}/v1/auth/me`, {
      headers: { Authorization: `Bearer ${QA_TOKEN}` },
      signal: AbortSignal.timeout(5000),
    });
  } catch {
    return fail(
      `No API answered at ${apiUrl}.\n` +
        `Start the QA API first:  cd apps/api && uv run python scripts/dev_qa_api.py\n` +
        `or point this app at the one that is running with MOCK_API_URL=<url>.`,
    );
  }
  if (me.status === 401 || me.status === 403) {
    return fail(
      `The API at ${apiUrl} rejected the UI QA stand-in token (HTTP ${me.status}).\n` +
        `That is a normal API that verifies real Clerk tokens, not the QA API, so every page would fail.\n` +
        `Start the QA API (apps/api/scripts/dev_qa_api.py; QA_API_PORT=<free port> if ${new URL(apiUrl).port} is taken)\n` +
        `and point this app at it with MOCK_API_URL=http://localhost:<that port>.`,
    );
  }
  if (!me.ok) return fail(`The API at ${apiUrl} answered /v1/auth/me with HTTP ${me.status}.`);
  const body = await me.json().catch(() => null);
  if (body?.email !== QA_EMAIL) {
    return fail(
      `The API at ${apiUrl} did not identify the UI QA stand-in user (got ${body?.email}).`,
    );
  }

  try {
    const preflight = await fetchImpl(`${apiUrl}/v1/auth/me`, {
      method: 'OPTIONS',
      headers: {
        Origin: webOrigin,
        'Access-Control-Request-Method': 'GET',
        'Access-Control-Request-Headers': 'authorization',
      },
      signal: AbortSignal.timeout(5000),
    });
    if (!preflight.ok) {
      return fail(
        `The QA API at ${apiUrl} does not allow browser calls from ${webOrigin} (CORS preflight HTTP ${preflight.status}).\n` +
          `Start it with QA_WEB_ORIGIN=${webOrigin}, or run this app on the port the API expects.`,
      );
    }
  } catch {
    return fail(`The CORS preflight to ${apiUrl} failed.`);
  }
  return { ok: true };
}
