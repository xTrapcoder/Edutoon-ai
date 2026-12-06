import { http, HttpResponse } from 'msw';
import { setupServer } from 'msw/node';

export const API = 'http://localhost:8000';

/**
 * What the API answers for `GET /v1/limits` unless a test says otherwise: the shipped policy of
 * one to ten minutes. It is a default handler, so it survives `resetHandlers` between tests; a
 * test that cares changes it with `server.use(limitsHandler(...))`.
 */
export const limitsHandler = (limits: { min?: number; max?: number } = {}) =>
  http.get(`${API}/v1/limits`, () =>
    HttpResponse.json({
      min_target_duration_ms: limits.min ?? 60_000,
      max_target_duration_ms: limits.max ?? 600_000,
    }),
  );

/** The network for every test: nothing else is handled until a test says what the API answers. */
export const server = setupServer(limitsHandler());
