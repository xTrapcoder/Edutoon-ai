import { availableParallelism } from 'node:os';
import path from 'node:path';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname),
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./test/setup.ts'],
    include: ['**/*.test.{ts,tsx}'],
    exclude: ['node_modules/**', '.next/**', 'test-support/**'],
    css: false,
    // Parallelism. Vitest's default is about one worker per logical core (20 on the development
    // machine). Every worker is a jsdom environment, so that many compete with each other and with
    // everything else on the machine for CPU and memory, and tests that pass alone then run past the
    // 5 s default timeout - measured on 2026-11-12: three full runs with the default failed 9 to 14
    // different tests with "Test timed out in 5000ms", while the same suite with 6 workers passed.
    // The cap, not a longer timeout, is the fix: a raised timeout would hide a genuinely slow test.
    // `availableParallelism` keeps it from exceeding a smaller machine's cores.
    maxWorkers: Math.min(6, availableParallelism()),
    // The existing tests describe the Clerk build (a mocked Clerk token). The anonymous build has
    // its own tests, which switch the mode themselves.
    env: { NEXT_PUBLIC_AUTH_MODE: 'clerk' },
  },
});
