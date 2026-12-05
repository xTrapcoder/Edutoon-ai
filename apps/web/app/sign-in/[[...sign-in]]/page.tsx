import { SignIn } from '@clerk/nextjs';
import type { Metadata } from 'next';
import { redirect } from 'next/navigation';
import { AuthLayout } from '@/components/brand/auth-layout';
import { isAnonymousMode } from '@/lib/auth/mode';

export const metadata: Metadata = { title: 'Sign in' };

export default function SignInPage() {
  // Nobody signs in while sign-in is switched off (`lib/auth/mode.ts`).
  if (isAnonymousMode) redirect('/dashboard');
  return (
    <AuthLayout>
      <SignIn appearance={{ variables: { colorPrimary: '#4f46e5', borderRadius: '8px' } }} />
    </AuthLayout>
  );
}
