import { screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { project } from '@/test/fixtures';
import { renderProjectPage, serveProject } from '@/test/render';
import { ProjectOverview } from './overview';

/**
 * Which source form the overview offers, by the project's own mode. A Keywords Only project has no
 * document, so it must never be offered a file upload.
 */
const PASTE = 'Paste or type the material here';

async function overviewFor(source_type: 'pdf' | 'pptx' | 'text' | 'topic') {
  serveProject({ project: project({ source_type }) });
  renderProjectPage(<ProjectOverview />);
  await waitFor(() => expect(screen.getByText('Next step')).toBeInTheDocument());
}

describe('The overview source form', () => {
  it('offers a PDF upload to a PDF project with no source', async () => {
    await overviewFor('pdf');
    expect(await screen.findByRole('button', { name: /Upload PDF/ })).toBeInTheDocument();
    expect(screen.queryByPlaceholderText(PASTE)).not.toBeInTheDocument();
  });

  it('offers a deck upload to a PowerPoint project with no source', async () => {
    await overviewFor('pptx');
    expect(await screen.findByRole('button', { name: /Upload deck/ })).toBeInTheDocument();
    expect(screen.queryByPlaceholderText(PASTE)).not.toBeInTheDocument();
  });

  it('offers the paste form, not an upload, to a pasted-text project with no source', async () => {
    await overviewFor('text');
    expect(await screen.findByPlaceholderText(PASTE)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Upload / })).not.toBeInTheDocument();
  });

  it('never offers a file upload to a Keywords Only project', async () => {
    await overviewFor('topic');
    expect(screen.queryByRole('button', { name: /^Upload / })).not.toBeInTheDocument();
    expect(screen.queryByPlaceholderText(PASTE)).not.toBeInTheDocument();
    expect(screen.queryByText(/Choose a PDF|Drop a PDF|\.pdf/i)).not.toBeInTheDocument();
  });
});
