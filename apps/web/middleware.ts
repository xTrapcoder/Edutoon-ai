import { clerkMiddleware, createRouteMatcher } from '@clerk/nextjs/server';
import { NextResponse } from 'next/server';

// Everything inside the product needs a signed-in user. The landing page and the Clerk
// sign-in / sign-up pages stay public.
const isProtectedRoute = createRouteMatcher([
  '/dashboard(.*)',
  '/projects(.*)',
  '/learn(.*)',
  '/admin(.*)',
]);

/**
 * In development a Clerk session lives in cookies for one host name, so `http://127.0.0.1:3000`
 * and `http://localhost:3000` behave like two different browsers: signed in on one, signed out on
 * the other. Sending `127.0.0.1` to `localhost` keeps one session (2026-10-27, the "sometimes
 * signed in, sometimes not" report). Never applied in production, where the host is the site's own.
 */
export function canonicalDevelopmentUrl(url: URL, environment: string | undefined): URL | null {
  if (environment === 'production' || url.hostname !== '127.0.0.1') return null;
  const canonical = new URL(url.toString());
  canonical.hostname = 'localhost';
  return canonical;
}

export default clerkMiddleware(async (auth, request) => {
  const canonical = canonicalDevelopmentUrl(request.nextUrl, process.env.NODE_ENV);
  if (canonical) return NextResponse.redirect(canonical);
  if (isProtectedRoute(request)) {
    await auth.protect();
  }
});

export const config = {
  matcher: [
    // Skip Next.js internals and static files, unless they are found in the search params.
    '/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)',
    // Always run for API routes.
    '/(api|trpc)(.*)',
  ],
};
