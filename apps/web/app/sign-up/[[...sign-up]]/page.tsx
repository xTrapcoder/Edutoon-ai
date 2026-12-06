import { SignUp } from '@clerk/nextjs';
import type { Metadata } from 'next';
import Link from 'next/link';
import { redirect } from 'next/navigation';
import { AuthLayout } from '@/components/brand/auth-layout';
import { isAnonymousMode } from '@/lib/auth/mode';
import { signUpIsOpen } from '@/lib/auth/sign-up-access';

export const metadata: Metadata = { title: 'Accept your invitation' };

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

export default async function SignUpPage({ searchParams }: { searchParams: SearchParams }) {
  // Nobody registers while sign-in is switched off (`lib/auth/mode.ts`).
  if (isAnonymousMode) redirect('/dashboard');
  const open = signUpIsOpen(await searchParams, process.env.NEXT_PUBLIC_ALLOW_OPEN_SIGN_UP);
  return (
    <AuthLayout>
      {open ? (
        <SignUp appearance={{ variables: { colorPrimary: '#4f46e5', borderRadius: '8px' } }} />
      ) : (
        <div className="max-w-sm rounded-xl border border-ink-200 bg-white p-6 text-center shadow-sm">
          <h1 className="text-lg font-semibold text-ink-900">Access is by invitation</h1>
          <p className="mt-2 text-sm text-ink-600">
            EduToon is for the company&rsquo;s own employees, and accounts are created from an
            invitation sent by an administrator. Use the link in your invitation email to set up
            your account.
          </p>
          <Link
            href="/sign-in"
            className="mt-4 inline-block text-sm font-semibold text-brand-700 hover:underline"
          >
            Already invited? Sign in
          </Link>
        </div>
      )}
    </AuthLayout>
  );
}
