import { clerkMiddleware, createRouteMatcher } from '@clerk/nextjs/server';
import { NextResponse, type NextRequest } from 'next/server';
import { isAnonymousMode } from '@/lib/auth/mode';

// In `clerk` mode everything inside the product needs a signed-in user. The landing page and the
// Clerk sign-in / sign-up pages stay public.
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

const clerk = clerkMiddleware(async (auth, request) => {
  const canonical = canonicalDevelopmentUrl(request.nextUrl, process.env.NODE_ENV);
  if (canonical) return NextResponse.redirect(canonical);
  if (isProtectedRoute(request)) {
    await auth.protect();
  }
});

/**
 * With sign-in switched off (`lib/auth/mode.ts`) no route is protected and Clerk is not involved:
 * the only things left to do are the development host redirect and sending the sign-in and sign-up
 * addresses (old bookmarks, Clerk links) to the dashboard.
 */
function anonymous(request: NextRequest) {
  const canonical = canonicalDevelopmentUrl(request.nextUrl, process.env.NODE_ENV);
  if (canonical) return NextResponse.redirect(canonical);
  if (/^\/(sign-in|sign-up)(\/|$)/.test(request.nextUrl.pathname)) {
    return NextResponse.redirect(new URL('/dashboard', request.url));
  }
  return NextResponse.next();
}

export default isAnonymousMode ? anonymous : clerk;

export const config = {
  matcher: [
    // Skip Next.js internals and static files, unless they are found in the search params.
    '/((?!_next|[^?]*\\.(?:html?|css|js(?!on)|jpe?g|webp|png|gif|svg|ttf|woff2?|ico|csv|docx?|xlsx?|zip|webmanifest)).*)',
    // Always run for API routes.
    '/(api|trpc)(.*)',
  ],
};
