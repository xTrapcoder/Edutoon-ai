import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { PROJECT_ID, project } from '@/test/fixtures';
import { renderWithClient } from '@/test/render';
import { API, limitsHandler, server } from '@/test/server';
import { TargetOverLimitNotice } from './target-over-limit';

describe('A target above the 10-minute maximum', () => {
  it('is said plainly, kept as it is until the owner changes it, and fixed with one click', async () => {
    let sent: unknown = null;
    server.use(
      http.patch(`${API}/v1/projects/${PROJECT_ID}`, async ({ request }) => {
        sent = await request.json();
        return HttpResponse.json(project({ target_duration_ms: 600_000 }));
      }),
    );
    renderWithClient(
      <TargetOverLimitNotice project={project({ target_duration_ms: 1_800_000 })} />,
    );

    expect(
      screen.getByText("This project's target of 30:00 is longer than the 10:00 maximum"),
    ).toBeInTheDocument();
    expect(sent).toBeNull(); // nothing changed until asked
    await userEvent.click(screen.getByRole('button', { name: 'Set the target to 10:00' }));
    await waitFor(() => expect(sent).toEqual({ target_duration_ms: 600_000 }));
  });

  it('says nothing for a target within the maximum', () => {
    const { container } = renderWithClient(
      <TargetOverLimitNotice project={project({ target_duration_ms: 600_000 })} />,
    );
    expect(container).toBeEmptyDOMElement();
  });
});

describe('the maximum the notice speaks of is the one the API reports', () => {
  it('flags an 8:00 target and offers 5:00 when the API allows only 5:00', async () => {
    server.use(limitsHandler({ max: 300_000 }));
    renderWithClient(<TargetOverLimitNotice project={project({ target_duration_ms: 480_000 })} />);

    expect(
      await screen.findByText("This project's target of 8:00 is longer than the 5:00 maximum"),
    ).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Set the target to 5:00' })).toBeInTheDocument();
  });

  it('says nothing for a 15:00 target when the API allows 20:00', async () => {
    server.use(limitsHandler({ max: 1_200_000 }));
    const { container } = renderWithClient(
      <TargetOverLimitNotice project={project({ target_duration_ms: 900_000 })} />,
    );

    await waitFor(() => expect(container).toBeEmptyDOMElement());
    expect(screen.queryByText(/maximum/)).not.toBeInTheDocument();
  });
});
