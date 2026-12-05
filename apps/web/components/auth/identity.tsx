'use client';

import { UserButton, useUser } from '@clerk/nextjs';
import { isAnonymousMode } from '@/lib/auth/mode';

/**
 * Who is using the app, as far as the screens need to say (a greeting, the account block).
 *
 * With sign-in switched off (`lib/auth/mode.ts`) nobody has a name or an address: the screens call
 * them a guest. With Clerk it is the signed-in person. Chosen once, at build time, so the hooks
 * below are never called conditionally.
 */
export interface Identity {
  firstName: string | null;
  fullName: string | null;
  email: string | undefined;
}

function useGuestIdentity(): Identity {
  return { firstName: null, fullName: 'Guest', email: undefined };
}

function useClerkIdentity(): Identity {
  const { user } = useUser();
  return {
    firstName: user?.firstName ?? null,
    fullName: user?.fullName ?? null,
    email: user?.primaryEmailAddress?.emailAddress,
  };
}

export const useIdentity: () => Identity = isAnonymousMode ? useGuestIdentity : useClerkIdentity;

/** Clerk's account menu, or - with sign-in off - a plain "Guest" avatar (there is nothing to manage). */
export function AccountMenu() {
  if (!isAnonymousMode) return <UserButton />;
  return (
    <span
      role="img"
      aria-label="Guest"
      className="flex size-8 items-center justify-center rounded-full bg-brand-600 text-xs font-semibold text-white"
    >
      G
    </span>
  );
}
