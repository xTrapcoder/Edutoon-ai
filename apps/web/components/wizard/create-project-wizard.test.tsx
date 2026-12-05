import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { PROJECT_ID, project, source, topic } from '@/test/fixtures';
import { router } from '@/test/navigation';
import { renderWithClient } from '@/test/render';
import { API, limitsHandler, server } from '@/test/server';
import { CreateProjectWizard } from './create-project-wizard';

vi.mock('@/lib/scope', () => ({
  // These tests exercise the dormant PowerPoint mode too, so it is offered here as well;
  // scope.test.tsx holds the real defaults (the three modes).
  OFFERED_MODES: ['pdf', 'keywords', 'both', 'pptx'],
  INSTRUCTIONS_OFFERED: true,
}));

const PDF = new File([new Uint8Array(1000)], 'electronics.pdf', { type: 'application/pdf' });
const DECK = new File([new Uint8Array(1000)], 'safety_induction.pptx', {
  type: 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
});

interface Call {
  path: string;
  key: string | null;
  body: unknown;
}
const shared = vi.hoisted(() => ({
  calls: [] as { path: string; key: string | null; body: unknown }[],
}));

// jsdom's File cannot go through Node's native FormData, so the one real multipart request is
// replaced by a recording stand-in; every other request in these tests goes through the real client.
vi.mock('@/lib/api/endpoints', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/lib/api/endpoints')>()),
  uploadSource: vi.fn(async (_projectId: string, file: File, key: string) => {
    shared.calls.push({ path: 'upload', key, body: { file: file.name } });
    return source();
  }),
}));

beforeEach(() => {
  shared.calls.length = 0;
});

/** Step 1 for a PDF + keywords project: a title, the PDF and a couple of keywords. */
async function fillSource() {
  await userEvent.type(screen.getByLabelText(/project title/i), 'Digital Electronics');
  await userEvent.click(screen.getByRole('radio', { name: /^PDF \+ Keywords/ }));
  await userEvent.upload(screen.getByLabelText(/drag and drop your pdf/i), PDF);
  await userEvent.type(screen.getByLabelText('Add a keyword'), 'Logic gates, Flip-flops{Enter}');
}

describe('Create project wizard', () => {
  it('asks for what is missing before moving on, and says what', async () => {
    renderWithClient(<CreateProjectWizard />);

    await userEvent.click(screen.getByRole('button', { name: 'Next' }));

    expect(await screen.findByText('Give your project a name.')).toBeInTheDocument();
    expect(screen.getByText('Choose a PDF to upload.')).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Add your source material' })).toBeInTheDocument();
  });

  it('offers the PDF and keyword modes, with PDF -> Video chosen to begin with', () => {
    renderWithClient(<CreateProjectWizard />);

    expect(screen.getByRole('radio', { name: /^PDF \u2192 Video/ })).toBeChecked(); // the default
    expect(screen.getByRole('radio', { name: /^Keywords \u2192 Video/ })).toBeEnabled();
    expect(screen.getByRole('radio', { name: /^PDF \+ Keywords \u2192 Video/ })).toBeEnabled();
    expect(screen.queryByRole('radio', { name: /^Scanned PDF/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('radio', { name: /^PDF \+ Instructions/ })).not.toBeInTheDocument();
    // A scan needs no mode of its own: the PDF mode says scanned pages are read on this machine.
    expect(screen.getByText(/read by OCR on this machine/)).toBeInTheDocument();
  });

  it('lets a PDF project carry optional instructions', async () => {
    const calls: Call[] = shared.calls;
    server.use(
      http.post(`${API}/v1/projects`, async ({ request }) => {
        calls.push({
          path: 'project',
          key: request.headers.get('idempotency-key'),
          body: await request.json(),
        });
        return HttpResponse.json(project(), { status: 201 });
      }),
    );
    renderWithClient(<CreateProjectWizard />);

    await userEvent.type(screen.getByLabelText(/project title/i), 'Beginner lesson');
    await userEvent.upload(screen.getByLabelText(/drag and drop your pdf/i), PDF);
    await userEvent.type(
      screen.getByLabelText(/^Instructions/),
      'Explain it to a complete beginner.',
    );
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Next' }));

    expect(await screen.findByText('Explain it to a complete beginner.')).toBeInTheDocument();
    await userEvent.click(await screen.findByRole('button', { name: 'Create project' }));

    await waitFor(() => expect(router.push).toHaveBeenCalledWith(`/projects/${PROJECT_ID}/topics`));
    expect(calls.map((call) => call.path)).toEqual(['project', 'upload']);
    expect(calls[0]?.body).toMatchObject({
      source_type: 'pdf',
      instructions: 'Explain it to a complete beginner.',
    });
  });

  it('creates a keywords-only project: no file, the topics saved, and says it is general knowledge', async () => {
    const calls: Call[] = shared.calls;
    server.use(
      http.post(`${API}/v1/projects`, async ({ request }) => {
        calls.push({
          path: 'project',
          key: request.headers.get('idempotency-key'),
          body: await request.json(),
        });
        return HttpResponse.json(project({ source_type: 'topic' }), { status: 201 });
      }),
      http.post(`${API}/v1/projects/${PROJECT_ID}/topics`, async ({ request }) => {
        calls.push({
          path: 'keywords',
          key: request.headers.get('idempotency-key'),
          body: await request.json(),
        });
        return HttpResponse.json({ items: [topic({ origin: 'user' })] }, { status: 201 });
      }),
    );
    renderWithClient(<CreateProjectWizard />);

    await userEvent.type(screen.getByLabelText(/project title/i), 'Mutual funds');
    await userEvent.click(screen.getByRole('radio', { name: /^Keywords \u2192 Video/ }));
    expect(screen.queryByLabelText(/drag and drop/i)).not.toBeInTheDocument();
    expect(screen.queryByLabelText(/^Instructions/)).not.toBeInTheDocument();
    expect(screen.getByRole('note')).toHaveTextContent(/general knowledge/);

    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    expect(await screen.findByText('Add the topics you want explained.')).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Add a keyword'), 'NAV, Expense ratio{Enter}');
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Next' }));
    expect(
      await screen.findByText(/general knowledge, not checked against a document/),
    ).toBeInTheDocument();
    await userEvent.click(await screen.findByRole('button', { name: 'Create project' }));

    await waitFor(() => expect(router.push).toHaveBeenCalledWith(`/projects/${PROJECT_ID}/topics`));
    expect(calls.map((call) => call.path)).toEqual(['project', 'keywords']);
    expect(calls[0]?.body).toMatchObject({ source_type: 'topic', title: 'Mutual funds' });
    expect(calls[0]?.body).not.toHaveProperty('instructions');
    expect(calls[1]?.body).toEqual({ keywords: ['NAV', 'Expense ratio'] });
  });

  it('sends no instructions when the box is left blank, and offers none for a deck', async () => {
    const calls: Call[] = shared.calls;
    server.use(
      http.post(`${API}/v1/projects`, async ({ request }) => {
        calls.push({
          path: 'project',
          key: request.headers.get('idempotency-key'),
          body: await request.json(),
        });
        return HttpResponse.json(project(), { status: 201 });
      }),
    );
    renderWithClient(<CreateProjectWizard />);

    expect(screen.getByLabelText(/^Instructions/)).toBeInTheDocument(); // PDF is the default
    await userEvent.click(screen.getByRole('radio', { name: /^PowerPoint deck/ }));
    expect(screen.queryByLabelText(/^Instructions/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('radio', { name: /^PDF \u2192 Video/ }));
    await userEvent.type(screen.getByLabelText(/project title/i), 'Chapter 2');
    await userEvent.upload(screen.getByLabelText(/drag and drop your pdf/i), PDF);
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Next' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Create project' }));

    await waitFor(() => expect(router.push).toHaveBeenCalled());
    expect(calls[0]?.body).not.toHaveProperty('instructions');
  });

  it('creates a PDF + keywords project with the chosen settings, uploads the PDF, then saves the keywords', async () => {
    const calls: Call[] = shared.calls;
    server.use(
      http.post(`${API}/v1/projects`, async ({ request }) => {
        const body = await request.json();
        calls.push({ path: 'project', key: request.headers.get('idempotency-key'), body });
        return HttpResponse.json(project({ source_type: 'pdf', title: 'Digital Electronics' }), {
          status: 201,
        });
      }),
      http.post(`${API}/v1/projects/${PROJECT_ID}/topics`, async ({ request }) => {
        const body = await request.json();
        calls.push({ path: 'keywords', key: request.headers.get('idempotency-key'), body });
        return HttpResponse.json({ items: [topic({ origin: 'user' })] }, { status: 201 });
      }),
    );

    renderWithClient(<CreateProjectWizard />);

    // Step 1: source.
    await fillSource();
    expect(screen.getByRole('list', { name: 'Keywords added' })).toHaveTextContent('Logic gates');
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));

    // Step 2: settings, defaulting to en-IN and 5:00. Any length to the second, not a preset.
    expect(
      await screen.findByRole('heading', { name: 'Configure generation settings' }),
    ).toBeInTheDocument();
    expect(screen.getByRole('radio', { name: /English \(India\)/ })).toBeChecked();
    const length = screen.getByLabelText('Target duration, minutes and seconds');
    expect(length).toHaveValue('5:00');
    await userEvent.clear(length);
    await userEvent.type(length, '7:30');
    await userEvent.click(screen.getByRole('radio', { name: /Vertical/ }));
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));

    // Step 3: review, then create.
    expect(await screen.findByRole('heading', { name: 'Review and create' })).toBeInTheDocument();
    expect(screen.getByText('Digital Electronics')).toBeInTheDocument();
    expect(screen.getByText('7 min 30 s')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Create project' }));

    await waitFor(() => expect(router.push).toHaveBeenCalledWith(`/projects/${PROJECT_ID}/topics`));
    expect(calls.map((call) => call.path)).toEqual(['project', 'upload', 'keywords']);
    expect(calls[0]?.body).toEqual({
      title: 'Digital Electronics',
      source_type: 'pdf',
      language: 'en-IN',
      orientation: 'vertical',
      target_duration_ms: 450_000,
    });
    expect(calls[2]?.body).toEqual({ keywords: ['Logic gates', 'Flip-flops'] });
    expect(calls.every((call) => call.key && call.key.length >= 8)).toBe(true);
    expect(new Set(calls.map((call) => call.key)).size).toBe(3);
  });

  it('creates a PowerPoint project: asks for a .pptx, names it from the file, uploads it, saves no keywords', async () => {
    const calls: Call[] = shared.calls;
    server.use(
      http.post(`${API}/v1/projects`, async ({ request }) => {
        calls.push({
          path: 'project',
          key: request.headers.get('idempotency-key'),
          body: await request.json(),
        });
        return HttpResponse.json(project({ source_type: 'pptx' }), { status: 201 });
      }),
    );
    renderWithClient(<CreateProjectWizard />);

    await userEvent.click(screen.getByRole('radio', { name: /^PowerPoint deck/ }));
    const dropzone = screen.getByLabelText(/drag and drop your powerpoint deck/i);
    expect(dropzone).toHaveAttribute('accept', expect.stringContaining('.pptx'));
    expect(screen.queryByLabelText('Add a keyword')).not.toBeInTheDocument();

    await userEvent.upload(dropzone, DECK, { applyAccept: false });
    expect(screen.getByLabelText(/project title/i)).toHaveValue('Safety induction');
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Next' }));
    expect(await screen.findByText('PowerPoint deck')).toBeInTheDocument();
    await userEvent.click(await screen.findByRole('button', { name: 'Create project' }));

    await waitFor(() => expect(router.push).toHaveBeenCalledWith(`/projects/${PROJECT_ID}/topics`));
    expect(calls.map((call) => call.path)).toEqual(['project', 'upload']);
    expect(calls[0]?.body).toMatchObject({ source_type: 'pptx', title: 'Safety induction' });
    expect(calls[1]?.body).toEqual({ file: 'safety_induction.pptx' });
  });

  it('says what is wrong with a file that is not a deck, including an older .ppt', async () => {
    renderWithClient(<CreateProjectWizard />);
    await userEvent.click(screen.getByRole('radio', { name: /^PowerPoint deck/ }));
    const dropzone = screen.getByLabelText(/drag and drop your powerpoint deck/i);

    await userEvent.type(screen.getByLabelText(/project title/i), 'Induction');
    await userEvent.upload(dropzone, new File([new Uint8Array(10)], 'old.ppt'), {
      applyAccept: false,
    });
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    expect(await screen.findByText(/older \.ppt files are not supported/i)).toBeInTheDocument();

    await userEvent.upload(dropzone, PDF, { applyAccept: false });
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    expect(await screen.findByText(/that is not a powerpoint deck/i)).toBeInTheDocument();
  });

  it('keeps the project and offers a retry when a later step fails, instead of starting over', async () => {
    let keywordAttempts = 0;
    let projectCreations = 0;
    server.use(
      http.post(`${API}/v1/projects`, () => {
        projectCreations += 1;
        return HttpResponse.json(project({ source_type: 'pdf' }), { status: 201 });
      }),
      http.post(`${API}/v1/projects/${PROJECT_ID}/topics`, () => {
        keywordAttempts += 1;
        return keywordAttempts === 1
          ? HttpResponse.json(
              { error: { code: 'internal_error', message: 'An unexpected error occurred.' } },
              { status: 500 },
            )
          : HttpResponse.json({ items: [topic({ origin: 'user' })] }, { status: 201 });
      }),
    );

    renderWithClient(<CreateProjectWizard />);
    await fillSource();
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Next' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Create project' }));

    expect(
      await screen.findByText(/your project was created, so nothing is lost/i),
    ).toBeInTheDocument();
    expect(router.push).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole('button', { name: 'Try again' }));

    await waitFor(() => expect(router.push).toHaveBeenCalledWith(`/projects/${PROJECT_ID}/topics`));
    expect(projectCreations).toBe(1);
    expect(keywordAttempts).toBe(2);
  });
});

describe('the target length the wizard will accept (the supported range is 1:00 to 10:00)', () => {
  async function toSettingsStep() {
    renderWithClient(<CreateProjectWizard />);
    await fillSource();
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    await screen.findByRole('heading', { name: 'Configure generation settings' });
    return screen.getByLabelText('Target duration, minutes and seconds');
  }

  it('states the real maximum in its own copy, never 30:00', { timeout: 20_000 }, async () => {
    await toSettingsStep();

    expect(screen.getByText(/Videos from 1:00 up to 10:00 are supported/)).toBeInTheDocument();
    expect(screen.queryByText(/30:00/)).not.toBeInTheDocument();
    expect(screen.queryByText(/up to 30/)).not.toBeInTheDocument();
  });

  it.each([
    ['10:01', 601_000],
    ['30', 1_800_000],
    ['0:59', 59_000],
  ])(
    'refuses a typed length of %s, keeps the last supported one, and never submits it',
    { timeout: 20_000 },
    async (typed, typedMs) => {
      const bodies: { target_duration_ms?: number }[] = [];
      server.use(
        http.post(`${API}/v1/projects`, async ({ request }) => {
          bodies.push((await request.json()) as { target_duration_ms?: number });
          return HttpResponse.json(project({ source_type: 'pdf' }), { status: 201 });
        }),
        http.post(`${API}/v1/projects/${PROJECT_ID}/topics`, async () =>
          HttpResponse.json({ items: [topic({ origin: 'user' })] }, { status: 201 }),
        ),
      );
      const length = await toSettingsStep();

      await userEvent.clear(length);
      await userEvent.type(length, typed);

      // The control says why, and the unsupported number is never what the form holds.
      expect(await screen.findByRole('alert')).toHaveTextContent(/not supported|Enter a length/);
      expect(length).toHaveAttribute('aria-invalid', 'true');

      await userEvent.click(screen.getByRole('button', { name: 'Next' }));
      await screen.findByRole('heading', { name: 'Review and create' });
      await userEvent.click(screen.getByRole('button', { name: 'Create project' }));

      await waitFor(() => expect(bodies).toHaveLength(1));
      const sent = bodies[0]?.target_duration_ms ?? 0;
      expect(sent).not.toBe(typedMs);
      expect(sent).toBeGreaterThanOrEqual(60_000);
      expect(sent).toBeLessThanOrEqual(600_000);
    },
  );

  it(
    'creates a project with exactly the 10:00 maximum when that is chosen, and never more',
    { timeout: 20_000 },
    async () => {
      const bodies: { target_duration_ms?: number }[] = [];
      server.use(
        http.post(`${API}/v1/projects`, async ({ request }) => {
          bodies.push((await request.json()) as { target_duration_ms?: number });
          return HttpResponse.json(project({ source_type: 'pdf' }), { status: 201 });
        }),
        http.post(`${API}/v1/projects/${PROJECT_ID}/topics`, async () =>
          HttpResponse.json({ items: [topic({ origin: 'user' })] }, { status: 201 }),
        ),
      );
      const length = await toSettingsStep();

      await userEvent.clear(length);
      await userEvent.type(length, '10');
      await userEvent.click(screen.getByRole('button', { name: 'Next' }));
      await screen.findByRole('heading', { name: 'Review and create' });
      await userEvent.click(screen.getByRole('button', { name: 'Create project' }));

      await waitFor(() => expect(bodies).toHaveLength(1));
      expect(bodies[0]?.target_duration_ms).toBe(600_000);
    },
  );
});

describe('the wizard takes the supported length from the API, not from a constant', () => {
  async function toSettingsStep() {
    renderWithClient(<CreateProjectWizard />);
    await fillSource();
    await userEvent.click(screen.getByRole('button', { name: 'Next' }));
    await screen.findByRole('heading', { name: 'Configure generation settings' });
    return screen.getByLabelText('Target duration, minutes and seconds');
  }

  it(
    'says 20:00 and creates a 15:00 project when the API allows 20:00',
    { timeout: 20_000 },
    async () => {
      const bodies: { target_duration_ms?: number }[] = [];
      server.use(
        limitsHandler({ max: 1_200_000 }),
        http.post(`${API}/v1/projects`, async ({ request }) => {
          bodies.push((await request.json()) as { target_duration_ms?: number });
          return HttpResponse.json(project({ source_type: 'pdf' }), { status: 201 });
        }),
        http.post(`${API}/v1/projects/${PROJECT_ID}/topics`, async () =>
          HttpResponse.json({ items: [topic({ origin: 'user' })] }, { status: 201 }),
        ),
      );
      const length = await toSettingsStep();

      expect(
        await screen.findByText(/Videos from 1:00 up to 20:00 are supported/),
      ).toBeInTheDocument();
      await userEvent.clear(length);
      await userEvent.type(length, '15');
      await userEvent.click(screen.getByRole('button', { name: 'Next' }));
      await screen.findByRole('heading', { name: 'Review and create' });
      await userEvent.click(screen.getByRole('button', { name: 'Create project' }));

      await waitFor(() => expect(bodies).toHaveLength(1));
      expect(bodies[0]?.target_duration_ms).toBe(900_000);
    },
  );

  it(
    'says 5:00 and never submits 7:00 when the API allows only 5:00',
    { timeout: 20_000 },
    async () => {
      const bodies: { target_duration_ms?: number }[] = [];
      server.use(
        limitsHandler({ max: 300_000 }),
        http.post(`${API}/v1/projects`, async ({ request }) => {
          bodies.push((await request.json()) as { target_duration_ms?: number });
          return HttpResponse.json(project({ source_type: 'pdf' }), { status: 201 });
        }),
        http.post(`${API}/v1/projects/${PROJECT_ID}/topics`, async () =>
          HttpResponse.json({ items: [topic({ origin: 'user' })] }, { status: 201 }),
        ),
      );
      const length = await toSettingsStep();
      expect(
        await screen.findByText(/Videos from 1:00 up to 5:00 are supported/),
      ).toBeInTheDocument();

      await userEvent.clear(length);
      await userEvent.type(length, '7');
      expect(await screen.findByRole('alert')).toHaveTextContent(
        /longer than 5:00 are not supported/,
      );
      await userEvent.click(screen.getByRole('button', { name: 'Next' }));
      await screen.findByRole('heading', { name: 'Review and create' });
      await userEvent.click(screen.getByRole('button', { name: 'Create project' }));

      await waitFor(() => expect(bodies).toHaveLength(1));
      expect(bodies[0]?.target_duration_ms).toBeLessThanOrEqual(300_000);
      expect(bodies[0]?.target_duration_ms).not.toBe(420_000);
    },
  );
});
