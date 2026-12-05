'use client';

import { ListTree } from 'lucide-react';
import type { ScriptCoverage, TopicCoverage } from '@edutoon/contracts';
import { Badge } from '@/components/ui/badge';
import { Card, CardBody, CardHeader } from '@/components/ui/card';
import { Alert, Skeleton } from '@/components/ui/feedback';
import { useScriptCoverage } from '@/lib/api/queries';
import type { Tone } from '@/lib/workflow';

type CoverageClass = TopicCoverage['coverage'];

/** The report for a project with no word limit: the count stands alone and nothing is "over". */
function withoutWordLimit(coverage: ScriptCoverage): ScriptCoverage {
  return {
    ...coverage,
    word_limit: null,
    over_word_limit: false,
    word_limit_truncated: null,
    topics_omitted_for_word_limit: [],
  };
}

const CLASSES: readonly { key: CoverageClass; label: string; tone: Tone }[] = [
  { key: 'full', label: 'Fully explained', tone: 'success' },
  { key: 'concise', label: 'Concise', tone: 'info' },
  { key: 'insufficient', label: 'Insufficient', tone: 'warning' },
  { key: 'missing', label: 'Missing', tone: 'danger' },
  { key: 'omitted', label: 'Left out (length or word limit)', tone: 'warning' },
  { key: 'no_evidence', label: 'No verified evidence', tone: 'warning' },
  { key: 'excluded', label: 'Not in the lesson', tone: 'neutral' },
];

const toneOf = (key: CoverageClass): Tone =>
  CLASSES.find((entry) => entry.key === key)?.tone ?? 'neutral';
/** A PDF project has no word limit, so nothing there is "left out" for it. */
const labelOf = (key: CoverageClass, limited = true): string =>
  key === 'omitted' && !limited
    ? 'Left out (length)'
    : (CLASSES.find((entry) => entry.key === key)?.label ?? key);

/** Whether a topic is taught in the lesson at all (not excluded, left out or without evidence). */
const inLesson = (topic: TopicCoverage): boolean =>
  topic.coverage !== 'excluded' && topic.coverage !== 'omitted' && topic.coverage !== 'no_evidence';

const seconds = (ms: number): string => `${Math.round(ms / 1000)} s`;

const topicsOf = (count: number): string => `${count} topic${count === 1 ? '' : 's'}`;

export interface ScriptSummary {
  /** "487 of 500 words". */
  words: string;
  tone: 'success' | 'warning' | 'danger';
  /** Short plain statements, most important first. */
  lines: string[];
}

/**
 * What the owner sees about the script as saved, in plain words: how many of the allowed words it
 * uses, whether it is ready, whether it has a conclusion, and which topics were left out to fit the
 * word limit. Every figure comes from the API's report of the stored script - nothing is computed
 * from the generation plan, so a refresh shows the same thing.
 */
export function scriptSummary(coverage: ScriptCoverage): ScriptSummary {
  // A PDF project has no word limit (`word_limit` is null): just the count, never "of null".
  const words =
    coverage.word_limit == null
      ? `${coverage.word_count} words`
      : `${coverage.word_count} of ${coverage.word_limit} words`;
  if (coverage.over_word_limit) {
    return {
      words,
      tone: 'danger',
      lines: [
        'Script requires regeneration',
        'It is over the word limit and cannot go any further.',
      ],
    };
  }
  const lines: string[] = [];
  lines.push(coverage.conclusion_present ? 'Conclusion included' : 'No conclusion in this script');
  if (coverage.word_limit_truncated === true)
    lines.push('Some of the written text was cut to fit the word limit');
  const forLimit = coverage.topics_omitted_for_word_limit.length;
  const otherOmitted = coverage.topics_omitted - forLimit;
  const short = coverage.counts.insufficient + coverage.counts.missing;
  if (forLimit > 0) lines.push(`${topicsOf(forLimit)} omitted to fit the word limit`);
  if (otherOmitted > 0) lines.push(`${topicsOf(otherOmitted)} omitted to fit the length`);
  if (short > 0) lines.push(`${topicsOf(short)} not explained enough`);
  if (forLimit === 0 && otherOmitted === 0 && short === 0)
    lines.push('All topics in the lesson are covered');
  lines.push(`${topicsOf(coverage.topics_covered)} covered`);
  const ready = coverage.conclusion_present && short === 0;
  return { words, tone: ready ? 'success' : 'warning', lines };
}

/** What one topic got, in a line: statements narrated, time, and the scenes and video. */
export function topicLine(topic: TopicCoverage): string {
  if (!inLesson(topic)) return topic.reasons.join(' ');
  const parts = [
    `${topic.claims_narrated} of ${topic.claims_given} verified statements narrated`,
    seconds(topic.narration_ms),
  ];
  if (topic.below_minimum) parts.push('under the minimum per topic');
  if (topic.definition_available)
    parts.push(topic.definition_narrated ? 'definition narrated' : 'definition not narrated');
  parts.push(topic.scene_count === 0 ? 'no scenes yet' : `${topic.scene_count} scenes`);
  if (topic.rendered) parts.push('in the video');
  return parts.join(' · ');
}

/** The headline: whether every topic in the lesson is explained, and what is not. */
export function coverageHeadline(coverage: ScriptCoverage): {
  tone: 'success' | 'warning' | 'info';
  title: string;
} {
  const { counts } = coverage;
  const short = counts.insufficient + counts.missing;
  const misplaced = coverage.off_topic.length + coverage.concept_mismatches.length;
  const below = coverage.below_minimum_count;
  if (coverage.complete && counts.omitted + counts.no_evidence + below > 0) {
    const parts: string[] = [];
    if (counts.omitted > 0)
      parts.push(
        `${counts.omitted} accepted topic${counts.omitted === 1 ? ' was' : 's were'} left out to fit the length`,
      );
    if (counts.no_evidence > 0)
      parts.push(
        `${counts.no_evidence} accepted topic${counts.no_evidence === 1 ? ' has' : 's have'} no verified evidence and ${counts.no_evidence === 1 ? 'is' : 'are'} not taught`,
      );
    if (below > 0)
      parts.push(
        `${below} topic${below === 1 ? ' has' : 's have'} less than the ${seconds(coverage.min_topic_ms)} minimum, because more could not be said in supported words`,
      );
    return {
      tone: 'warning',
      title: `Every topic in the lesson is explained; ${parts.join('; ')}`,
    };
  }
  if (coverage.complete)
    return {
      tone: 'success',
      title: coverage.rendered_output
        ? 'Every topic in the lesson is explained and in the video'
        : 'Every topic in the lesson is explained and shown in scenes',
    };
  if (short > 0)
    return {
      tone: 'warning',
      title: `${short} topic${short === 1 ? ' is' : 's are'} not explained meaningfully`,
    };
  if (misplaced > 0)
    return {
      tone: 'warning',
      title: `${misplaced} passage${misplaced === 1 ? ' needs' : 's need'} review: the heading and the content do not match`,
    };
  return { tone: 'info', title: 'Every topic is explained; scenes or the video are not finished' };
}

export function CoverageCard({
  projectId,
  scriptId,
  wordLimited = true,
}: {
  projectId: string;
  scriptId: string;
  /** False for a PDF project: there is no word limit to report, whatever the response says. */
  wordLimited?: boolean;
}) {
  const { data: stored, isPending, isError } = useScriptCoverage(projectId, scriptId);
  const coverage = stored && !wordLimited ? withoutWordLimit(stored) : stored;

  return (
    <Card>
      <CardHeader
        icon={<ListTree className="size-5" aria-hidden />}
        title="Topic coverage"
        description="Every topic found in your material, and how much of the lesson explains it - measured from what is narrated, not from a title appearing."
      />
      <CardBody className="space-y-4">
        {isPending ? <Skeleton className="h-24" /> : null}
        {isError ? (
          <p className="text-sm text-ink-500">The coverage report could not be loaded.</p>
        ) : null}
        {coverage ? <CoverageBody coverage={coverage} /> : null}
      </CardBody>
    </Card>
  );
}

function CoverageBody({ coverage }: { coverage: ScriptCoverage }) {
  const headline = coverageHeadline(coverage);
  const summary = scriptSummary(coverage);
  const lessonTopics = coverage.topics.filter(inLesson);
  const source = coverage.inventory_source;
  return (
    <>
      <section aria-label="Script length and coverage" className="space-y-2">
        <Alert tone={summary.tone} title={summary.words}>
          {summary.lines.join(' · ')}
        </Alert>
        {coverage.topics_omitted_for_word_limit.length > 0 ? (
          <details className="rounded-md border border-line">
            <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-ink-800">
              Omitted to fit the word limit ({coverage.topics_omitted_for_word_limit.length})
            </summary>
            <ul className="space-y-1 px-3 py-2 text-[13px] text-ink-600">
              {coverage.topics_omitted_for_word_limit.map((title) => (
                <li key={title}>
                  {title} &mdash; could not be explained properly in the words available. It stays
                  in your topic list; nothing was deleted.
                </li>
              ))}
            </ul>
          </details>
        ) : null}
      </section>
      <Alert tone={headline.tone} title={headline.title}>
        {coverage.lesson_topic_count} of the {coverage.inventory_count} topics found are in the
        lesson.
      </Alert>
      <ul className="flex flex-wrap gap-1.5" aria-label="Coverage counts">
        {CLASSES.map((entry) => (
          <li key={entry.key}>
            <Badge tone={entry.tone}>
              {labelOf(entry.key, coverage.word_limit != null)}: {coverage.counts[entry.key]}
            </Badge>
          </li>
        ))}
      </ul>
      {coverage.grouped_sections ? (
        <p className="text-[13px] text-ink-500">
          More topics were accepted than separate sections fit in the target length, so neighbouring
          topics share sections. Each is still measured on its own below.
        </p>
      ) : null}
      {coverage.coverage_repairs.length > 0 ? (
        <p className="text-[13px] text-ink-500">
          {coverage.coverage_repairs.length} topic
          {coverage.coverage_repairs.length === 1 ? ' was' : 's were'} left out by the writer and
          given one of {coverage.coverage_repairs.length === 1 ? 'its' : 'their'} own verified
          statements, read out as it stands.
        </p>
      ) : null}
      {source.windows !== null && source.chars_total !== null ? (
        <p className="text-[13px] text-ink-500">
          Topics were found by reading the whole document in {source.windows} part
          {source.windows === 1 ? '' : 's'}
          {source.truncated ? ', within the pages your instructions named' : ''}.
          {source.front_matter_set_aside.length > 0
            ? ` Set aside as pages that teach nothing: ${source.front_matter_set_aside.join(', ')}.`
            : ''}
        </p>
      ) : null}
      {coverage.off_topic.length > 0 || coverage.concept_mismatches.length > 0 ? (
        <section aria-label="Passages to review" className="space-y-2">
          <p className="text-[13px] text-ink-600">
            A heading is not proof of content. These passages were checked against the verified
            statements they cite:
          </p>
          <ul className="space-y-2">
            {coverage.off_topic.map((passage) => (
              <li
                key={`off-${passage.segment_index}`}
                className="rounded-md border border-line px-3 py-2 text-[13px]"
              >
                <p className="font-medium text-ink-900">
                  Passage {passage.segment_index + 1} is under &ldquo;{passage.topic_title}&rdquo;
                  but explains{' '}
                  {passage.explains_titles.length > 0
                    ? passage.explains_titles.map((title) => `“${title}”`).join(', ')
                    : 'another subject'}
                </p>
                <p className="text-ink-600">{passage.narration_text}</p>
              </li>
            ))}
            {coverage.concept_mismatches.map((passage) => (
              <li
                key={`concept-${passage.segment_index}`}
                className="rounded-md border border-line px-3 py-2 text-[13px]"
              >
                <p className="font-medium text-ink-900">
                  Passage {passage.segment_index + 1} names {passage.concepts.join(', ')}, which the
                  statements it cites do not state
                </p>
                <p className="text-ink-600">{passage.narration_text}</p>
              </li>
            ))}
          </ul>
          <p className="text-[12px] text-ink-500">
            Write a new version of the script to place each fact under its own topic.
          </p>
        </section>
      ) : null}
      <details className="rounded-md border border-line">
        <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-ink-800">
          Topic by topic ({coverage.topics.length})
        </summary>
        <ol className="max-h-96 divide-y divide-line overflow-y-auto">
          {[
            ...lessonTopics,
            ...coverage.topics.filter((t) => t.coverage === 'omitted'),
            ...coverage.topics.filter((t) => t.coverage === 'no_evidence'),
            ...coverage.topics.filter((t) => t.coverage === 'excluded'),
          ].map((topic) => (
            <li key={topic.topic_id} className="space-y-1 px-3 py-2">
              <div className="flex flex-wrap items-start justify-between gap-x-2 gap-y-1">
                <span
                  className="min-w-0 break-words text-sm font-medium text-ink-900"
                  style={{ paddingLeft: `${topic.depth * 12}px` }}
                >
                  {topic.title}
                </span>
                <Badge tone={toneOf(topic.coverage)}>
                  {labelOf(topic.coverage, coverage.word_limit != null)}
                </Badge>
              </div>
              <p className="text-[12px] text-ink-500">{topicLine(topic)}</p>
              {inLesson(topic) && topic.reasons.length > 0 ? (
                <p className="text-[12px] text-ink-600">{topic.reasons.join(' ')}</p>
              ) : null}
            </li>
          ))}
        </ol>
      </details>
    </>
  );
}
