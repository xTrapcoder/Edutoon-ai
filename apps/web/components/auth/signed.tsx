import { Show } from '@clerk/nextjs';
import type { ReactNode } from 'react';
import { isAnonymousMode } from '@/lib/auth/mode';

/**
 * What the landing page shows to people who are, or are not, signed in. With sign-in switched off
 * (`lib/auth/mode.ts`) everybody counts as "in": nothing asks them to sign in.
 */
export function SignedInOnly({ children }: { children: ReactNode }) {
  return isAnonymousMode ? <>{children}</> : <Show when="signed-in">{children}</Show>;
}

export function SignedOutOnly({ children }: { children: ReactNode }) {
  return isAnonymousMode ? null : <Show when="signed-out">{children}</Show>;
}
