import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { PROJECT_ID, project } from '@/test/fixtures';
import { renderWithClient } from '@/test/render';
import { API, server } from '@/test/server';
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
