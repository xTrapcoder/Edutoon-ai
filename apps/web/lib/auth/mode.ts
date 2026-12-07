/**
 * How this build identifies people. One switch (`NEXT_PUBLIC_AUTH_MODE`), read at build time:
 *
 * - `anonymous` (the default for the current release): nobody signs in. The browser gets a private
 *   session from the API (`lib/auth/anonymous-session.ts`) and every page opens straight away. The
 *   API must run with `AUTH_MODE=anonymous` too.
 * - `clerk`: the original behaviour - Clerk sign-in, invitations and roles. Nothing about it was
 *   removed; set `NEXT_PUBLIC_AUTH_MODE=clerk` (and `AUTH_MODE=clerk` on the API) and rebuild.
 */
export type AuthMode = 'anonymous' | 'clerk';

export const AUTH_MODE: AuthMode =
  process.env.NEXT_PUBLIC_AUTH_MODE === 'clerk' ? 'clerk' : 'anonymous';

export const isAnonymousMode = AUTH_MODE === 'anonymous';
