import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { delay, http, HttpResponse } from 'msw';
import { useState } from 'react';
import { describe, expect, it } from 'vitest';
import { durationRangeFrom, FALLBACK_DURATION_RANGE } from '@/lib/generation-settings';
import { renderWithClient } from '@/test/render';
import { API, limitsHandler, server } from '@/test/server';
import {
  GenerationSettingsFields,
  type GenerationSettingsValue,
} from './generation-settings-fields';

/**
 * The longest target comes from the API (`GET /v1/limits`), not from a number kept in the web app
 * (2026-11-12). Each test here changes what the server answers and nothing else, and the form
 * follows: if a constant were still hard-coded in the web app, these would fail.
 */

function Harness({ initial = 300_000 }: { initial?: number }) {
  const [value, setValue] = useState<GenerationSettingsValue>({
    orientation: 'horizontal',
    durationMs: initial,
    language: 'en-IN',
  });
  return (
    <>
      <GenerationSettingsFields value={value} onChange={setValue} />
      <output aria-label="chosen">{value.durationMs}</output>
    </>
  );
}

const box = () => screen.getByLabelText('Target duration, minutes and seconds');
const slider = () => screen.getByLabelText('Target duration');
const chosen = () => screen.getByLabelText('chosen').textContent;

describe('the length control follows the limit the API reports', () => {
  it('offers up to 5:00 when the API says 5:00: slider, labels and message', async () => {
    server.use(limitsHandler({ max: 300_000 }));
    renderWithClient(<Harness />);

    await waitFor(() => expect(slider()).toHaveAttribute('max', '300000'));
    expect(screen.getByText(/Any length from 1:00 to 5:00, to the second/)).toBeInTheDocument();
    expect(
      screen.getByText('Videos longer than 5:00 are not supported yet.', { exact: false }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/10:00/)).not.toBeInTheDocument();
  });

  it('refuses a length over the reported maximum that the shipped 10:00 would have allowed', async () => {
    server.use(limitsHandler({ max: 300_000 }));
    renderWithClient(<Harness initial={120_000} />);
    await waitFor(() => expect(slider()).toHaveAttribute('max', '300000'));

    await userEvent.clear(box());
    await userEvent.type(box(), '7');

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Videos longer than 5:00 are not supported yet. Enter a length from 1:00 to 5:00.',
    );
    expect(chosen()).not.toBe('420000'); // 7:00 was never chosen
  });

  it('accepts a length beyond 10:00 when the API says 20:00, with no web constant changed', async () => {
    server.use(limitsHandler({ max: 1_200_000 }));
    renderWithClient(<Harness />);
    await waitFor(() => expect(slider()).toHaveAttribute('max', '1200000'));

    await userEvent.clear(box());
    await userEvent.type(box(), '15');

    await waitFor(() => expect(chosen()).toBe('900000'));
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByText(/Any length from 1:00 to 20:00/)).toBeInTheDocument();
  });

  it('uses the shipped 1:00 to 10:00 policy when the limits cannot be loaded, and still works', async () => {
    server.use(http.get(`${API}/v1/limits`, () => HttpResponse.json({}, { status: 500 })));
    renderWithClient(<Harness />);

    // The control is usable straight away, on the fallback.
    expect(slider()).toHaveAttribute('max', '600000');
    expect(screen.getByText(/Any length from 1:00 to 10:00/)).toBeInTheDocument();
    await userEvent.clear(box());
    await userEvent.type(box(), '8');
    expect(chosen()).toBe('480000');
    await userEvent.clear(box());
    await userEvent.type(box(), '11');
    expect(await screen.findByRole('alert')).toHaveTextContent(/longer than 10:00/);
  });

  it('ignores an answer that makes no sense, rather than building a form nobody can fill in', async () => {
    server.use(
      http.get(`${API}/v1/limits`, () =>
        HttpResponse.json({ min_target_duration_ms: 600_000, max_target_duration_ms: 60_000 }),
      ),
    );
    renderWithClient(<Harness />);

    await waitFor(() => expect(slider()).toHaveAttribute('max', '600000'));
    expect(slider()).toHaveAttribute('min', '60000');
  });
});

describe('loading, failure and fallback', () => {
  it('shows the shipped range while the answer is on its way, then follows the answer', async () => {
    server.use(
      http.get(`${API}/v1/limits`, async () => {
        await delay(200);
        return HttpResponse.json({
          min_target_duration_ms: 60_000,
          max_target_duration_ms: 300_000,
        });
      }),
    );
    renderWithClient(<Harness />);

    // Loading: the control is already usable, on the fallback.
    expect(slider()).toHaveAttribute('max', String(FALLBACK_DURATION_RANGE.maxMs));
    expect(screen.getByText(/Any length from 1:00 to 10:00/)).toBeInTheDocument();

    // Loaded: the server's number replaces it, nothing else changed.
    await waitFor(() => expect(slider()).toHaveAttribute('max', '300000'));
    expect(screen.getByText(/Any length from 1:00 to 5:00/)).toBeInTheDocument();
  });

  it('stays on the shipped range, usable, when the request fails at the network', async () => {
    server.use(http.get(`${API}/v1/limits`, () => HttpResponse.error()));
    renderWithClient(<Harness />);

    await userEvent.clear(box());
    await userEvent.type(box(), '9');
    expect(chosen()).toBe('540000');
    expect(slider()).toHaveAttribute('max', '600000');
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it.each([
    ['no answer', undefined],
    ['strings', { min_target_duration_ms: '60000', max_target_duration_ms: '300000' }],
    ['fractions', { min_target_duration_ms: 60_000, max_target_duration_ms: 300_000.5 }],
    [
      'a maximum under the minimum',
      { min_target_duration_ms: 120_000, max_target_duration_ms: 60_000 },
    ],
    ['a zero maximum', { min_target_duration_ms: 60_000, max_target_duration_ms: 0 }],
    ['a negative minimum', { min_target_duration_ms: -1, max_target_duration_ms: 300_000 }],
    ['missing fields', {}],
  ])('falls back on %s', (_name, answer) => {
    expect(durationRangeFrom(answer as Parameters<typeof durationRangeFrom>[0])).toEqual(
      FALLBACK_DURATION_RANGE,
    );
  });

  it('passes a sensible answer through unchanged', () => {
    expect(
      durationRangeFrom({ min_target_duration_ms: 30_000, max_target_duration_ms: 1_800_000 }),
    ).toEqual({ minMs: 30_000, maxMs: 1_800_000 });
  });
});

describe('no second copy of the limit in the web app', () => {
  /** Every non-test source file under the folders that ship to the browser. */
  function sources(dir: string): string[] {
    return readdirSync(dir).flatMap((name) => {
      const path = join(dir, name);
      if (statSync(path).isDirectory()) return name === 'node_modules' ? [] : sources(path);
      return /\.(ts|tsx)$/.test(name) && !/\.test\.|\.d\.ts$/.test(name) ? [path] : [];
    });
  }

  it('keeps the shipped fallback in one file and writes no other ten-minute figure', () => {
    const root = process.cwd();
    const holders = ['app', 'components', 'lib']
      .flatMap((folder) => sources(join(root, folder)))
      .filter((file) =>
        /(?<![\d_])600_?000(?![\d_])|10 \* MS_PER_MINUTE|MAX_SUPPORTED_DURATION/.test(
          readFileSync(file, 'utf8'),
        ),
      )
      .map((file) => relative(root, file).split(sep).join('/'));

    expect(holders).toEqual(['lib/generation-settings.ts']);
  });
});
