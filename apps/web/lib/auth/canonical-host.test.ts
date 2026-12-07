import { describe, expect, it, vi } from 'vitest';

vi.mock('@clerk/nextjs/server', () => ({
  clerkMiddleware: (handler: unknown) => handler,
  createRouteMatcher: () => () => false,
}));

describe('One development host, so one Clerk session', () => {
  it('sends 127.0.0.1 to localhost in development, keeping the path and query', async () => {
    const { canonicalDevelopmentUrl } = await import('../../middleware');
    const target = canonicalDevelopmentUrl(
      new URL('http://127.0.0.1:3000/projects/abc/script?x=1'),
      'development',
    );
    expect(target?.toString()).toBe('http://localhost:3000/projects/abc/script?x=1');
  });

  it('leaves localhost alone, and never redirects in production', async () => {
    const { canonicalDevelopmentUrl } = await import('../../middleware');
    expect(canonicalDevelopmentUrl(new URL('http://localhost:3000/'), 'development')).toBeNull();
    expect(canonicalDevelopmentUrl(new URL('http://127.0.0.1:3000/'), 'production')).toBeNull();
  });
});
