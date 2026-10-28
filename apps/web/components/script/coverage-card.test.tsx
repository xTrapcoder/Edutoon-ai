import { screen } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import type { ScriptCoverage, TopicCoverage } from '@edutoon/contracts';
import { PROJECT_ID } from '@/test/fixtures';
import { renderWithClient } from '@/test/render';
import { API, server } from '@/test/server';
import { CoverageCard, coverageHeadline, topicLine } from './coverage-card';

const SCRIPT = '01a00000-0000-7000-8000-00000000c0de';

function topic(overrides: Partial<TopicCoverage> = {}): TopicCoverage {
  return {
    topic_id: crypto.randomUUID(),
    title: 'Risk',
    depth: 0,
    status: 'accepted',
    coverage: 'full',
    claims_given: 4,
    claims_narrated: 3,
    narration_ms: 24_000,
    definition_available: true,
    definition_narrated: true,
    segment_indexes: [0, 1],
    scene_count: 3,
    rendered: true,
    reasons: [],
    ...overrides,
  };
}

function coverage(overrides: Partial<ScriptCoverage> = {}): ScriptCoverage {
  return {
    script_id: SCRIPT,
    complete: false,
    inventory_count: 3,
    lesson_topic_count: 2,
    counts: { full: 1, concise: 0, insufficient: 1, missing: 0, excluded: 1 },
    narration_ms: 30_000,
    rendered_output: true,
    output_duration_ms: 30_500,
    grouped_sections: true,
    concise_coverage: true,
    coverage_repairs: [{ topic: 'Return', claim: 'Return is gain over time.' }],
    inventory_source: {
      windows: 4,
      chars_read: 120_000,
      chars_total: 120_000,
      truncated: false,
      front_matter_set_aside: ['Acknowledgements'],
    },
    topics: [
      topic(),
      topic({
        title: 'Return',
        coverage: 'insufficient',
        claims_narrated: 0,
        narration_ms: 2_000,
        reasons: ['Named in the script, but none of its verified statements is narrated.'],
      }),
      topic({ title: 'Acid rain', status: 'rejected', coverage: 'excluded', reasons: ['Rejected by the owner.'] }),
    ],
    ...overrides,
  };
}

describe('Topic coverage', () => {
  it('says plainly when topics are not explained, never calling the lesson complete', () => {
    expect(coverageHeadline(coverage())).toEqual({
      tone: 'warning',
      title: '1 topic is not explained meaningfully',
    });
    expect(coverageHeadline(coverage({ complete: true })).tone).toBe('success');
  });

  it('describes what a topic got from what was narrated, shown and rendered', () => {
    expect(topicLine(topic())).toBe(
      '3 of 4 verified statements narrated · 24 s · definition narrated · 3 scenes · in the video',
    );
  });

  it('shows the counts, the shared sections, the repairs and how the document was read', async () => {
    server.use(
      http.get(`${API}/v1/projects/${PROJECT_ID}/scripts/${SCRIPT}/coverage`, () =>
        HttpResponse.json(coverage()),
      ),
    );
    renderWithClient(<CoverageCard projectId={PROJECT_ID} scriptId={SCRIPT} />);

    expect(await screen.findByText('1 topic is not explained meaningfully')).toBeInTheDocument();
    expect(screen.getByText('Insufficient: 1')).toBeInTheDocument();
    expect(screen.getByText(/neighbouring topics share sections/)).toBeInTheDocument();
    expect(screen.getByText(/1 topic was left out by the writer/)).toBeInTheDocument();
    expect(screen.getByText(/whole document in 4 parts/)).toBeInTheDocument();
    expect(screen.getByText(/Acknowledgements/)).toBeInTheDocument();
    expect(screen.getByText('Acid rain')).toBeInTheDocument();
  });
});
