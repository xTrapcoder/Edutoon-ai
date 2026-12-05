import { screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { job, scriptDetail, source, topic } from '@/test/fixtures';
import { renderProjectPage, serveProject } from '@/test/render';
import { ScriptPage } from './script-view';

/**
 * Layout regression for the Script Studio at the `lg` breakpoint (a 1024 to 1279 px window; found
 * 2026-11-13 in a real browser at 1024 px).
 *
 * At `lg` the page is two columns (sections | script) and the cards on the right drop BELOW both,
 * starting in the sections column (`lg:col-span-2`, three cards across). The sections list was
 * `lg:sticky lg:top-24`: a sticky box is held at the top of the window until the end of its grid
 * container, not of its row, so once the reader scrolled down to the cards the list stayed pinned
 * on top of them (the Approval and Video cards ran under it). From `xl` the cards have a column of
 * their own (`xl:col-span-1`), so nothing sits under the list and it may stay sticky there.
 *
 * jsdom has no layout, so this pins the rule that prevents it: at no breakpoint may the section
 * list be sticky while the cards are placed under its column. (A pixel check in a real browser is
 * recorded in docs/master-checklist.md.)
 */

const approved = scriptDetail({ status: 'approved' });

function classesOf(element: Element): string[] {
  return element.className.split(/\s+/).filter(Boolean);
}

async function layoutParts() {
  serveProject({
    sources: [source()],
    topics: [topic()],
    jobs: [job({ kind: 'extract_topics' })],
    scripts: [approved],
    scriptDetail: approved,
  });
  renderProjectPage(<ScriptPage />, 'script');
  const nav = await screen.findByRole('navigation', { name: 'Script sections' });
  const column = nav.parentElement;
  const aside = await screen.findByRole('complementary', {
    name: 'Project settings and approval',
  });
  if (!column) throw new Error('the section list has no column');
  return { column: classesOf(column), aside: classesOf(aside) };
}

describe('Script Studio layout: the section list and the cards beneath it', () => {
  it.each(['lg', 'xl'])(
    'does not keep the section list sticky at %s while the cards sit under its column',
    async (breakpoint) => {
      const { column, aside } = await layoutParts();

      const sticky = column.includes(`${breakpoint}:sticky`);
      const cardsUnderIt = aside.includes(`${breakpoint}:col-span-2`);

      expect(sticky && cardsUnderIt).toBe(false);
    },
  );

  it('still keeps the section list sticky in the wide layout, where the cards have their own column', async () => {
    const { column, aside } = await layoutParts();

    expect(column).toContain('xl:sticky');
    expect(column).toContain('xl:top-24');
    expect(aside).toContain('xl:col-span-1');
  });

  it('does not make the list sticky in the single-column layout', async () => {
    const { column } = await layoutParts();

    expect(column.filter((name) => name.includes('sticky') && !name.includes(':'))).toEqual([]);
  });
});
