import { ClerkProvider } from '@clerk/nextjs';
import type { Metadata, Viewport } from 'next';
import { Inter } from 'next/font/google';
import './globals.css';
import { isAnonymousMode } from '@/lib/auth/mode';
import { Providers } from './providers';

const inter = Inter({ subsets: ['latin'], variable: '--font-inter', display: 'swap' });

export const metadata: Metadata = {
  title: { default: 'EduToon AI', template: '%s · EduToon AI' },
  description:
    'Turn your learning material into a verified, cited script - every claim traced back to your source.',
};

export const viewport: Viewport = {
  themeColor: '#181751',
  width: 'device-width',
  initialScale: 1,
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  const page = (
    <html lang="en-GB" className={inter.variable}>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
  // With sign-in switched off (`lib/auth/mode.ts`) Clerk is not loaded at all, so a missing or
  // wrong Clerk key cannot break the app. Switching back to `clerk` mounts it exactly as before.
  if (isAnonymousMode) return page;
  return (
    <ClerkProvider
      signInUrl="/sign-in"
      signUpUrl="/sign-up"
      signInFallbackRedirectUrl="/dashboard"
      signUpFallbackRedirectUrl="/dashboard"
    >
      {page}
    </ClerkProvider>
  );
}
