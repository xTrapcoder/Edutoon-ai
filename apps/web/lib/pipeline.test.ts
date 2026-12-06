import { describe, expect, it } from 'vitest';
import {
  claim,
  job,
  project,
  renderOutput,
  renderProgressStatus,
  renderStatus,
  script,
  scriptDetail,
  segmentAudio,
  segmentStoryboard,
  scene,
  source,
  storyboardStatus,
  synthesisStatus,
  topic,
} from '@/test/fixtures';
import {
  derivePipeline,
  pickRenderStatus,
  PIPELINE_ORDER,
  type PipelineInput,
  type PipelineStageId,
} from './pipeline';
import { deriveWorkflow } from './workflow';

const pdf = project({ source_type: 'pdf' });
/** Keywords Mode: the only mode with a word limit. */
const keywordsProject = project({ source_type: 'topic' });

/** Build the pipeline for a project from what the API would return. */
function pipeline(over: Partial<PipelineInput> & { project?: typeof pdf } = {}) {
  const base = {
    project: over.project ?? pdf,
    sources: [source()],
    topics: [topic({ status: 'accepted' })],
    jobs: [job({ kind: 'extract_topics' })],
    scripts: [],
    claims: [claim()],
    ...over,
  };
  const workflow = deriveWorkflow(base);
  return derivePipeline({ ...base, workflow });
}

const statuses = (stages: ReturnType<typeof pipeline>) =>
  Object.fromEntries(stages.map((stage) => [stage.id, stage.status])) as Record<
    PipelineStageId,
    string
  >;

const approved = script({ status: 'approved', measured_duration_ms: 60_000 });
const detail = scriptDetail({ status: 'approved', measured_duration_ms: 60_000 });
const [segment] = detail.segments;
if (!segment) throw new Error('fixture must have a segment');

const narrated = synthesisStatus({
  script: approved,
  segments: [
    {
      id: segment.id,
      segment_index: 0,
      estimated_duration_ms: 60_000,
      audio: segmentAudio({ measured_duration_ms: 58_000 }),
    },
  ],
});
const storyboardDone = storyboardStatus({
  script: approved,
  segments: [
    segmentStoryboard({ id: segment.id, is_ready: true, scenes: [scene(), scene({ id: 'x' })] }),
  ],
  ready_segment_count: 1,
  not_ready_segment_ids: [],
  is_complete: true,
});

describe('derivePipeline', () => {
  it('lists the eight stages in order, each linking to its own page', () => {
    const stages = pipeline();
    expect(stages.map((stage) => stage.id)).toEqual([...PIPELINE_ORDER]);
    expect(stages.map((stage) => stage.label)).toEqual([
      'Source',
      'Settings',
      'Topics',
      'Claims',
      'Script',
      'Narration',
      'Storyboard',
      'Video',
    ]);
    expect(stages.find((stage) => stage.id === 'video')?.href).toMatch(/\/video$/);
    expect(stages.find((stage) => stage.id === 'narration')?.href).toMatch(/\/narration$/);
  });

  it('shows nothing as completed for a project with no PDF, and blocks every later stage', () => {
    const result = statuses(
      pipeline({ sources: [], topics: [], jobs: [], claims: [], scripts: [] }),
    );
    expect(result).toEqual({
      source: 'pending',
      settings: 'completed',
      topics: 'blocked',
      claims: 'blocked',
      script: 'blocked',
      narration: 'blocked',
      storyboard: 'blocked',
      video: 'blocked',
    });
  });

  it('reports the real project settings, never an invented one', () => {
    const stages = pipeline({
      project: project({ orientation: 'vertical', language: 'en-GB', target_duration_ms: 180_000 }),
    });
    expect(stages.find((stage) => stage.id === 'settings')?.detail).toBe(
      'Vertical · 3 minutes · English (UK)',
    );
  });

  it('moves from source to claims as the API reports each stage', () => {
    expect(statuses(pipeline({ sources: [source({ status: 'processing' })] })).source).toBe(
      'processing',
    );
    expect(statuses(pipeline({ sources: [source({ status: 'failed' })] })).source).toBe('failed');
    const result = statuses(pipeline());
    expect(result.source).toBe('completed');
    expect(result.topics).toBe('completed');
    expect(result.claims).toBe('completed');
    expect(result.script).toBe('pending');
  });

  it('marks running and failed jobs as such', () => {
    expect(
      statuses(pipeline({ topics: [], jobs: [job({ kind: 'extract_topics', status: 'running' })] }))
        .topics,
    ).toBe('processing');
    expect(
      statuses(pipeline({ topics: [], jobs: [job({ kind: 'extract_topics', status: 'failed' })] }))
        .topics,
    ).toBe('failed');
    expect(
      statuses(
        pipeline({
          claims: [],
          jobs: [
            job({ kind: 'extract_topics' }),
            job({ kind: 'extract_claims', status: 'queued' }),
          ],
        }),
      ).claims,
    ).toBe('processing');
  });

  it('does not count claims as done when none is supported', () => {
    const stages = pipeline({ claims: [claim({ status: 'unsupported' })] });
    expect(statuses(stages).claims).toBe('pending');
    expect(stages.find((stage) => stage.id === 'claims')?.detail).toBe(
      '1 claim checked · none supported yet',
    );
    expect(statuses(stages).script).toBe('blocked');
  });

  it('counts general-knowledge statements of a topic-only lesson as done, and says what they are', () => {
    const stages = pipeline({
      claims: [claim({ status: 'general_knowledge' }), claim({ status: 'general_knowledge' })],
    });
    expect(statuses(stages).claims).toBe('completed');
    expect(stages.find((stage) => stage.id === 'claims')?.detail).toBe(
      '2 statements from general knowledge · not checked against a document',
    );
    expect(statuses(stages).script).toBe('pending');
  });

  it('holds narration back until the script is approved', () => {
    const draft = pipeline({ scripts: [script({ status: 'draft' })] });
    expect(statuses(draft).script).toBe('pending');
    expect(statuses(draft).narration).toBe('blocked');
    expect(draft.find((stage) => stage.id === 'narration')?.blocker).toBe(
      'Approve the script first.',
    );
  });

  it('walks the script stage through pending, writing, review, over the limit, failed and approved', () => {
    const detailOf = (over: Parameters<typeof script>[0], mode = keywordsProject) =>
      pipeline({ project: mode, scripts: [script(over)] }).find((stage) => stage.id === 'script')!;

    expect(detailOf({ status: 'pending' })).toMatchObject({ status: 'processing' });
    expect(detailOf({ status: 'failed' })).toMatchObject({ status: 'failed' });
    expect(detailOf({ status: 'approved' })).toMatchObject({ status: 'completed' });

    // A draft awaits the person's approval: pending, with its real word count.
    expect(detailOf({ status: 'draft', word_count: 412, word_limit: 500 })).toMatchObject({
      status: 'pending',
      detail: 'Ready for your review · 412 words - approve it to continue',
    });
    expect(detailOf({ status: 'draft' }).detail).toBe(
      'Ready for your review - approve it to continue',
    );
    // At the limit is fine; one over is not "ready" - it cannot be approved.
    expect(detailOf({ status: 'draft', word_count: 500, word_limit: 500 }).status).toBe('pending');
    expect(detailOf({ status: 'draft', word_count: 937, word_limit: 500 })).toMatchObject({
      status: 'failed',
      detail: 'Over the 500-word limit — regeneration required · 937 words',
    });
  });

  it('does not mark a PDF script failed for its word count: 522, 800 and 1,200 words proceed', () => {
    const detailOf = (over: Parameters<typeof script>[0]) =>
      pipeline({ project: pdf, scripts: [script(over)] }).find((stage) => stage.id === 'script')!;

    for (const words of [522, 800, 1200]) {
      // The API says there is no limit ...
      expect(detailOf({ status: 'draft', word_count: words, word_limit: null }).status).toBe(
        'pending',
      );
      // ... and an older response that still says "over 500" is not believed for a PDF project.
      const stale = detailOf({
        status: 'draft',
        word_count: words,
        word_limit: 500,
        over_word_limit: true,
      });
      expect(stale.status).toBe('pending');
      expect(stale.detail).not.toMatch(/word limit|regeneration/i);
    }
    expect(
      detailOf({ status: 'approved', word_count: 800, word_limit: 500, over_word_limit: true })
        .status,
    ).toBe('completed');
  });

  it('never shows a legacy over-limit script as ready or approved, and blocks what follows', () => {
    const stages = (over: Parameters<typeof script>[0]) =>
      pipeline({ project: keywordsProject, scripts: [script(over)] });
    const byId = (list: ReturnType<typeof stages>, id: string) =>
      list.find((stage) => stage.id === id)!;

    for (const status of ['draft', 'approved'] as const) {
      // The API's own verdict (`over_word_limit`) is what counts ...
      const list = stages({ status, word_count: 937, word_limit: 500, over_word_limit: true });
      expect(byId(list, 'script')).toMatchObject({
        status: 'failed',
        detail: 'Over the 500-word limit — regeneration required · 937 words',
      });
      // ... and nothing downstream is offered: narration waits for an approved script.
      expect(byId(list, 'narration').status).toBe('blocked');
      expect(byId(list, 'storyboard').status).toBe('blocked');
      expect(byId(list, 'video').status).toBe('blocked');
    }
    // A verdict of "within the limit" is believed, whatever the figures.
    expect(
      byId(
        stages({ status: 'draft', word_count: 400, word_limit: 500, over_word_limit: false }),
        'script',
      ).status,
    ).toBe('pending');
  });

  it('reports narration from the measured duration, the API gate for a narrated script', () => {
    const notYet = pipeline({
      scripts: [approved],
      synthesis: synthesisStatus({ script: script({ status: 'approved' }) }),
    });
    expect(statuses(notYet).script).toBe('completed');
    expect(statuses(notYet).narration).toBe('pending');
    expect(statuses(notYet).storyboard).toBe('blocked');

    const done = pipeline({ scripts: [approved], synthesis: narrated });
    expect(statuses(done).narration).toBe('completed');
    expect(done.find((stage) => stage.id === 'narration')?.detail).toBe('1 section · 1 minute');

    const running = pipeline({
      scripts: [approved],
      synthesis: synthesisStatus({
        script: script({ status: 'approved' }),
        job: job({ kind: 'synthesise_voice', status: 'running' }),
      }),
    });
    expect(statuses(running).narration).toBe('processing');
  });

  it('reports the storyboard once narration is complete', () => {
    expect(statuses(pipeline({ scripts: [approved], synthesis: narrated })).storyboard).toBe(
      'checking',
    );
    const stages = pipeline({
      scripts: [approved],
      synthesis: narrated,
      storyboard: storyboardDone,
    });
    expect(statuses(stages).storyboard).toBe('completed');
    expect(stages.find((stage) => stage.id === 'storyboard')?.detail).toBe('2 scenes · 1 section');
    expect(statuses(stages).video).toBe('checking');
  });

  it('shows the finished video with the fps the API reports, and a running render as processing', () => {
    const base = { scripts: [approved], synthesis: narrated, storyboard: storyboardDone };
    const finished = pipeline({
      ...base,
      render: renderStatus({
        is_complete: true,
        output: renderOutput({ quality: 'high', width: 1280, height: 720, fps: 60 }),
        quality: 'high',
      }),
      renderJob: null,
    });
    expect(statuses(finished).video).toBe('completed');
    expect(finished.find((stage) => stage.id === 'video')?.detail).toContain('60 FPS');
    expect(finished.find((stage) => stage.id === 'video')?.detail).toContain('1280×720');

    const rendering = pipeline({
      ...base,
      render: renderStatus(),
      renderJob: job({ kind: 'render_video', status: 'running' }),
      renderProgress: renderProgressStatus().progress,
    });
    expect(statuses(rendering).video).toBe('processing');

    expect(statuses(pipeline({ ...base, render: renderStatus(), renderJob: null })).video).toBe(
      'pending',
    );
  });

  it("passes the render guard's own blocker through instead of hiding it", () => {
    const stages = pipeline({
      scripts: [approved],
      synthesis: narrated,
      storyboard: storyboardDone,
      render: renderStatus({ blockers: ['There is not enough free disk space.'] }),
      renderJob: null,
    });
    const video = stages.find((stage) => stage.id === 'video');
    expect(video?.status).toBe('blocked');
    expect(video?.blocker).toBe('There is not enough free disk space.');
  });

  it('says a stage could not be checked rather than waiting for ever', () => {
    const stages = pipeline({
      scripts: [approved],
      failed: new Set<PipelineStageId>(['narration']),
    });
    expect(statuses(stages).narration).toBe('unknown');
  });
});

describe('derivePipeline for a keywords-only project', () => {
  const keywords = project({ source_type: 'topic' });
  const own = (over: Parameters<typeof topic>[0]) => topic({ origin: 'user', ...over });
  const run = (over: Partial<PipelineInput> = {}) =>
    pipeline({ project: keywords, sources: [], jobs: [], claims: [], ...over });
  const stage = (stages: ReturnType<typeof pipeline>, id: PipelineStageId) =>
    stages.find((entry) => entry.id === id);

  it('starts with every keyword needing review: topics pending, nothing after them ready', () => {
    const stages = run({
      topics: [own({ id: 'a', status: 'proposed' }), own({ id: 'b', status: 'proposed' })],
    });
    expect(stage(stages, 'topics')).toMatchObject({
      status: 'pending',
      detail: '2 to review · 0 accepted · 0 rejected',
    });
    expect(statuses(stages)).toMatchObject({
      source: 'completed',
      topics: 'pending',
      claims: 'blocked',
      script: 'blocked',
    });
  });

  it('is still pending while a single keyword is undecided', () => {
    const stages = run({
      topics: [own({ id: 'a', status: 'accepted' }), own({ id: 'b', status: 'proposed' })],
    });
    expect(stage(stages, 'topics')).toMatchObject({
      status: 'pending',
      detail: '1 to review · 1 accepted · 0 rejected',
    });
  });

  it('is pending, with its own words, when every keyword was rejected', () => {
    const stages = run({ topics: [own({ status: 'rejected' })] });
    expect(stage(stages, 'topics')).toMatchObject({
      status: 'pending',
      detail: 'Accept at least one topic',
    });
  });

  it('completes only when every keyword has a decision and one is accepted', () => {
    const stages = run({
      topics: [own({ id: 'a', status: 'accepted' }), own({ id: 'b', status: 'rejected' })],
    });
    expect(stage(stages, 'topics')).toMatchObject({
      status: 'completed',
      detail: '1 accepted · 1 rejected',
    });
    expect(stage(stages, 'claims')?.status).toBe('pending');
  });

  it('never reports claims as completed while the topics still need review', () => {
    // The screenshots: Topics "Ready to extract" beside Claims "Completed".
    const stages = run({
      topics: [own({ status: 'proposed' })],
      jobs: [job({ kind: 'extract_claims', status: 'succeeded' })],
      claims: [claim({ status: 'general_knowledge' as never })],
    });
    expect(stage(stages, 'topics')?.status).toBe('pending');
    expect(stage(stages, 'claims')?.status).toBe('blocked');
  });

  it('shows claims as completed once the topics are reviewed and claims exist', () => {
    const stages = run({
      topics: [own({ status: 'accepted' })],
      jobs: [job({ kind: 'extract_claims', status: 'succeeded' })],
      claims: [claim()],
    });
    expect(stage(stages, 'topics')?.status).toBe('completed');
    expect(stage(stages, 'claims')?.status).toBe('completed');
  });

  it('reflects a decision changed later: sending a topic back to review reopens the stage', () => {
    const decided = run({
      topics: [own({ status: 'accepted' })],
      jobs: [job({ kind: 'extract_claims', status: 'succeeded' })],
      claims: [claim()],
    });
    const reopened = run({
      topics: [own({ status: 'proposed' })],
      jobs: [job({ kind: 'extract_claims', status: 'succeeded' })],
      claims: [claim()],
    });
    expect(stage(decided, 'topics')?.status).toBe('completed');
    expect(stage(reopened, 'topics')?.status).toBe('pending');
    expect(stage(reopened, 'claims')?.status).toBe('blocked');
  });
});

describe('pickRenderStatus', () => {
  const none = renderStatus({ output: null });
  const finished = renderStatus({
    quality: 'high',
    is_complete: true,
    output: renderOutput({ quality: 'high' }),
  });
  const stale = renderStatus({ output: renderOutput(), is_complete: false });

  it('prefers a finished, current video over one that merely exists', () => {
    expect(pickRenderStatus([stale, finished])).toBe(finished);
    expect(pickRenderStatus([none, stale])).toBe(stale);
    expect(pickRenderStatus([none, undefined])).toBe(none);
    expect(pickRenderStatus([undefined, undefined])).toBeUndefined();
  });
});
