import { screen } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import type { ScriptCoverage, TopicCoverage } from '@edutoon/contracts';
import { PROJECT_ID } from '@/test/fixtures';
import { renderWithClient } from '@/test/render';
import { API, server } from '@/test/server';
import { CoverageCard, coverageHeadline, scriptSummary, topicLine } from './coverage-card';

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
    off_topic_segment_indexes: [],
    below_minimum: false,
    ...overrides,
  };
}

function coverage(overrides: Partial<ScriptCoverage> = {}): ScriptCoverage {
  return {
    script_id: SCRIPT,
    complete: false,
    inventory_count: 3,
    lesson_topic_count: 2,
    counts: {
      full: 1,
      concise: 0,
      insufficient: 1,
      missing: 0,
      excluded: 1,
      omitted: 0,
      no_evidence: 0,
    },
    narration_ms: 30_000,
    rendered_output: true,
    output_duration_ms: 30_500,
    grouped_sections: true,
    concise_coverage: true,
    min_topic_ms: 0,
    below_minimum_count: 0,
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
      topic({
        title: 'Acid rain',
        status: 'rejected',
        coverage: 'excluded',
        reasons: ['Rejected by the owner.'],
      }),
    ],
    off_topic: [],
    concept_mismatches: [],
    word_count: 412,
    word_limit: 500,
    over_word_limit: false,
    word_limit_truncated: false,
    conclusion_present: true,
    topics_covered: 1,
    topics_omitted: 0,
    topics_omitted_for_word_limit: [],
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

  it('flags a heading whose passage explains another topic, and a concept named with the wrong claim', async () => {
    // Regression: "Taxation in PMS" narrated investors' goals under its heading (NISM workbook).
    const report = coverage({
      counts: {
        full: 1,
        concise: 0,
        insufficient: 0,
        missing: 0,
        excluded: 1,
        omitted: 0,
        no_evidence: 0,
      },
      off_topic: [
        {
          segment_index: 42,
          topic_id: crypto.randomUUID(),
          topic_title: 'Taxation in PMS',
          narration_text: 'Different investors have varying goals, such as capital preservation.',
          explains_titles: ['Investments and Securities Markets'],
        },
      ],
      concept_mismatches: [
        {
          segment_index: 39,
          topic_id: null,
          topic_title: 'Software Testing Levels',
          narration_text: 'Next, we have integration testing.',
          concepts: ['integration testing'],
        },
      ],
    });
    expect(coverageHeadline(report)).toEqual({
      tone: 'warning',
      title: '2 passages need review: the heading and the content do not match',
    });
    server.use(
      http.get(`${API}/v1/projects/${PROJECT_ID}/scripts/${SCRIPT}/coverage`, () =>
        HttpResponse.json(report),
      ),
    );
    renderWithClient(<CoverageCard projectId={PROJECT_ID} scriptId={SCRIPT} />);

    expect(
      await screen.findByText(
        /Passage 43 is under .Taxation in PMS. but explains .Investments and Securities Markets./,
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(/Passage 40 names integration testing/)).toBeInTheDocument();
  });

  it('never calls a lesson with omitted topics fully covered', () => {
    // Owner's rule (2026-10-29): topics left out to fit the length are reported, not hidden.
    expect(
      coverageHeadline(
        coverage({
          complete: true,
          counts: {
            full: 3,
            concise: 1,
            insufficient: 0,
            missing: 0,
            excluded: 0,
            omitted: 9,
            no_evidence: 0,
          },
        }),
      ),
    ).toEqual({
      tone: 'warning',
      title:
        'Every topic in the lesson is explained; 9 accepted topics were left out to fit the length',
    });
  });

  it('says when accepted topics have no verified evidence and are not taught', () => {
    expect(
      coverageHeadline(
        coverage({
          complete: true,
          counts: {
            full: 2,
            concise: 0,
            insufficient: 0,
            missing: 0,
            excluded: 0,
            omitted: 0,
            no_evidence: 1,
          },
        }),
      ),
    ).toEqual({
      tone: 'warning',
      title:
        'Every topic in the lesson is explained; 1 accepted topic has no verified evidence and is not taught',
    });
  });
});

describe('a topic under the minimum per topic', () => {
  it('is named in the headline and on its line, never passed off as fully explained', () => {
    const report = coverage({
      complete: true,
      counts: {
        full: 1,
        concise: 1,
        insufficient: 0,
        missing: 0,
        excluded: 0,
        omitted: 22,
        no_evidence: 0,
      },
      min_topic_ms: 23_000,
      below_minimum_count: 1,
    });
    const headline = coverageHeadline(report);
    expect(headline.tone).toBe('warning');
    expect(headline.title).toContain('22 accepted topics were left out to fit the length');
    expect(headline.title).toContain('1 topic has less than the 23 s minimum');
    expect(
      topicLine(topic({ coverage: 'concise', narration_ms: 10_302, below_minimum: true })),
    ).toContain('under the minimum per topic');
  });
});

describe('the script summary (length, conclusion, omitted topics)', () => {
  it('shows N of 500 words, the conclusion and that every topic is covered', () => {
    const summary = scriptSummary(
      coverage({ counts: { ...coverage().counts, insufficient: 0 }, topics_covered: 4 }),
    );
    expect(summary.words).toBe('412 of 500 words');
    expect(summary.tone).toBe('success');
    expect(summary.lines).toEqual([
      'Conclusion included',
      'All topics in the lesson are covered',
      '4 topics covered',
    ]);
  });

  it('says how many topics were omitted to fit the word limit, and never "all covered"', () => {
    const summary = scriptSummary(
      coverage({
        word_count: 487,
        counts: { ...coverage().counts, insufficient: 0, omitted: 3 },
        topics_omitted: 3,
        topics_omitted_for_word_limit: ['A', 'B', 'C'],
        topics_covered: 9,
      }),
    );
    expect(summary.words).toBe('487 of 500 words');
    expect(summary.lines).toContain('3 topics omitted to fit the word limit');
    expect(summary.lines).not.toContain('All topics in the lesson are covered');
  });

  it('reports a cut and a missing conclusion without calling the script ready', () => {
    const summary = scriptSummary(
      coverage({ word_limit_truncated: true, conclusion_present: false }),
    );
    expect(summary.tone).toBe('warning');
    expect(summary.lines).toContain('No conclusion in this script');
    expect(summary.lines).toContain('Some of the written text was cut to fit the word limit');
  });

  it('says regeneration is required for a script over the limit', () => {
    const summary = scriptSummary(coverage({ word_count: 937, over_word_limit: true }));
    expect(summary.words).toBe('937 of 500 words');
    expect(summary.tone).toBe('danger');
    expect(summary.lines[0]).toBe('Script requires regeneration');
  });

  it('shows only the count for a PDF project, which has no word limit', () => {
    const summary = scriptSummary(
      coverage({ word_count: 800, word_limit: null, over_word_limit: false }),
    );
    expect(summary.words).toBe('800 words');
    expect(summary.words).not.toMatch(/null|of/);
    expect(summary.tone).not.toBe('danger');
    expect(summary.lines).not.toContain('Script requires regeneration');
  });

  it('shows a PDF project its word count with no maximum, and keeps the genuine warnings', async () => {
    server.use(
      http.get(`${API}/v1/projects/${PROJECT_ID}/scripts/${SCRIPT}/coverage`, () =>
        // An older response: 522 of 500, over, "regeneration required".
        HttpResponse.json(
          coverage({
            word_count: 522,
            word_limit: 500,
            over_word_limit: true,
            word_limit_truncated: true,
            topics_omitted: 1,
            topics_omitted_for_word_limit: ['Hybrid funds'],
          }),
        ),
      ),
    );
    renderWithClient(<CoverageCard projectId={PROJECT_ID} scriptId={SCRIPT} wordLimited={false} />);

    expect(await screen.findByText('522 words')).toBeInTheDocument();
    expect(screen.queryByText(/522 of 500/)).not.toBeInTheDocument();
    expect(screen.queryByText(/requires regeneration/)).not.toBeInTheDocument();
    expect(screen.queryByText(/word limit/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Left out \(length or word limit\)/)).not.toBeInTheDocument();
    // Genuine findings are still reported.
    expect(screen.getByText('1 topic is not explained meaningfully')).toBeInTheDocument();
    expect(screen.getByText('Insufficient: 1')).toBeInTheDocument();
  });

  it('keeps the 500-word limit for Keywords Mode', async () => {
    server.use(
      http.get(`${API}/v1/projects/${PROJECT_ID}/scripts/${SCRIPT}/coverage`, () =>
        HttpResponse.json(coverage({ word_count: 501, over_word_limit: true })),
      ),
    );
    renderWithClient(<CoverageCard projectId={PROJECT_ID} scriptId={SCRIPT} />);

    expect(await screen.findByText('501 of 500 words')).toBeInTheDocument();
    expect(screen.getByText(/Script requires regeneration/)).toBeInTheDocument();
  });

  it('is rendered from the API report and lists the omitted topics with the reason', async () => {
    server.use(
      http.get(`${API}/v1/projects/${PROJECT_ID}/scripts/${SCRIPT}/coverage`, () =>
        HttpResponse.json(
          coverage({ topics_omitted: 1, topics_omitted_for_word_limit: ['Hybrid funds'] }),
        ),
      ),
    );
    renderWithClient(<CoverageCard projectId={PROJECT_ID} scriptId={SCRIPT} />);

    expect(await screen.findByText('412 of 500 words')).toBeInTheDocument();
    expect(screen.getByText(/1 topic omitted to fit the word limit/)).toBeInTheDocument();
    expect(screen.getByText(/Hybrid funds/)).toBeInTheDocument();
  });
});

describe('the topic-by-topic list in a narrow card', () => {
  it('lets a topic title and its badge wrap instead of running out of the card', async () => {
    // At the `lg` breakpoint the card is about 208 px wide, so a title and a badge side by side
    // were wider than the row and were cut off inside the scrolling list (seen at 1024 px).
    server.use(
      http.get(`${API}/v1/projects/${PROJECT_ID}/scripts/${SCRIPT}/coverage`, () =>
        HttpResponse.json(coverage()),
      ),
    );
    renderWithClient(<CoverageCard projectId={PROJECT_ID} scriptId={SCRIPT} />);

    const row = (await screen.findByText('Acid rain')).parentElement;

    expect(row?.className.split(/\s+/)).toContain('flex-wrap');
  });
});
