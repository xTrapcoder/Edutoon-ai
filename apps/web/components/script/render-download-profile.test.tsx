import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import {
  job,
  PROJECT_ID,
  renderOutput,
  renderProgressStatus,
  renderScene,
  renderStatus,
  scene,
  scriptDetail,
  segmentStoryboard,
  source,
  storyboardStatus,
  topic,
} from '@/test/fixtures';
import { renderProjectPage, serveProject } from '@/test/render';
import { API, server } from '@/test/server';
import { ScriptPage } from './script-view';

/**
 * Which video the normal "Download MP4" action serves (2026-11-12).
 *
 * The download is the video the render card is showing: the selection's profile decides both the
 * file that is fetched (`?quality=`) and its name. The selection opens on Final when a Final video
 * exists, on the half-size Preview otherwise (the preview-first review workflow is deliberate), and
 * the person's own choice always wins. These tests pin that, by the request the page really makes.
 */

/** Under a full parallel run the page needs longer than testing-library's one-second default. */
const SLOW = { timeout: 8_000 };
vi.setConfig({ testTimeout: 20_000 });

const base = `${API}/v1/projects/${PROJECT_ID}`;
const ready = {
  sources: [source()],
  topics: [topic()],
  jobs: [job({ kind: 'extract_topics' })],
};
const approvedDetail = scriptDetail({ status: 'approved', measured_duration_ms: 60_000 });
const [approvedSegment] = approvedDetail.segments;
if (!approvedSegment) throw new Error('fixture must have a segment');
const completeStoryboard = storyboardStatus({
  script: approvedDetail,
  segments: [
    segmentStoryboard({
      id: approvedSegment.id,
      is_ready: true,
      scenes: [scene({ id: '00000000-0000-4000-8000-0000000000a1', scene_index: 0 })],
    }),
  ],
  ready_segment_count: 1,
  not_ready_segment_ids: [],
  is_complete: true,
});

const finished = (quality: 'low' | 'high', width: number, height: number) =>
  renderStatus({
    quality,
    scenes: [
      renderScene({
        position: 0,
        scene_index: 0,
        segment_id: approvedSegment.id,
        state: 'ready',
      }),
    ],
    ready_count: 1,
    needs_render_count: 0,
    is_complete: true,
    output_is_current: true,
    output: renderOutput({ quality, width, height }),
  });

/** Serve a render status per quality, and record which quality each video request asks for. */
function serveVideos(by: {
  low?: ReturnType<typeof renderStatus>;
  high?: ReturnType<typeof renderStatus>;
}) {
  const requested: string[] = [];
  serveProject({
    ...ready,
    scripts: [approvedDetail],
    scriptDetail: approvedDetail,
    storyboardStatus: completeStoryboard,
    renderStatus: by.low ?? renderStatus({ quality: 'low' }),
    renderProgress: renderProgressStatus(),
  });
  server.use(
    http.get(`${base}/scripts/:id/render`, ({ request }) => {
      const quality = new URL(request.url).searchParams.get('quality');
      return HttpResponse.json(
        quality === 'high'
          ? (by.high ?? renderStatus({ quality: 'high' }))
          : (by.low ?? renderStatus({ quality: 'low' })),
      );
    }),
    http.get(`${base}/scripts/:id/render/video`, ({ request }) => {
      const url = new URL(request.url);
      requested.push(`${url.searchParams.get('orientation')}/${url.searchParams.get('quality')}`);
      return HttpResponse.arrayBuffer(new Uint8Array([0, 0, 0, 24, 102, 116, 121, 112]).buffer, {
        headers: { 'content-type': 'video/mp4' },
      });
    }),
  );
  return requested;
}

beforeEach(() => {
  vi.stubGlobal(
    'URL',
    Object.assign(URL, { createObjectURL: () => 'blob:test-video', revokeObjectURL: () => {} }),
  );
});
afterEach(() => vi.unstubAllGlobals());

describe('the Download MP4 action and the render profile', () => {
  it('serves the half-size Preview when only a Preview has been made, and says so', async () => {
    const requested = serveVideos({ low: finished('low', 640, 360) });

    renderProjectPage(<ScriptPage />, 'script');

    const download = await screen.findByRole('link', { name: /download mp4/i }, SLOW);
    expect(download).toHaveAttribute('download', 'video-horizontal-low.mp4');
    expect(screen.getByRole('radio', { name: /preview/i })).toBeChecked();
    expect(screen.getByText(/640 × 360 ·/)).toBeInTheDocument();
    expect(requested).toEqual(['horizontal/low']);
  });

  it('serves the Final video when a Final exists, without being asked, even beside a Preview', async () => {
    const requested = serveVideos({
      low: finished('low', 640, 360),
      high: finished('high', 1280, 720),
    });

    renderProjectPage(<ScriptPage />, 'script');

    const download = await screen.findByRole('link', { name: /download mp4/i }, SLOW);
    await waitFor(
      () => expect(download).toHaveAttribute('download', 'video-horizontal-high.mp4'),
      SLOW,
    );
    expect(screen.getByRole('radio', { name: /final/i })).toBeChecked();
    expect(await screen.findByText(/1280 × 720 ·/, undefined, SLOW)).toBeInTheDocument();
    // Once the selection has settled on Final, the video that is fetched last is the Final one.
    await waitFor(() => expect(requested.at(-1)).toBe('horizontal/high'), SLOW);
  });

  it('keeps Preview available as an explicit choice, and the choice wins', async () => {
    const requested = serveVideos({
      low: finished('low', 640, 360),
      high: finished('high', 1280, 720),
    });
    const downloadName = () =>
      screen.getByRole('link', { name: /download mp4/i }).getAttribute('download');

    renderProjectPage(<ScriptPage />, 'script');
    await waitFor(() => expect(downloadName()).toBe('video-horizontal-high.mp4'), SLOW);

    await userEvent.click(screen.getByRole('radio', { name: /preview/i }));
    await waitFor(() => expect(downloadName()).toBe('video-horizontal-low.mp4'), SLOW);
    await waitFor(() => expect(requested.at(-1)).toBe('horizontal/low'), SLOW);

    await userEvent.click(screen.getByRole('radio', { name: /final/i }));
    await waitFor(() => expect(downloadName()).toBe('video-horizontal-high.mp4'), SLOW);
    await waitFor(() => expect(requested.at(-1)).toBe('horizontal/high'), SLOW);
  });

  it('offers no download, and fetches no video, when none has been rendered', async () => {
    const requested = serveVideos({});

    renderProjectPage(<ScriptPage />, 'script');

    await screen.findByRole('radio', { name: /preview/i }, SLOW);
    expect(screen.getByRole('radio', { name: /preview/i })).toBeChecked();
    expect(screen.queryByRole('link', { name: /download mp4/i })).toBeNull();
    expect(requested).toEqual([]);
  });
});
