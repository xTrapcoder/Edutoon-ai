import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { ScriptChecks } from '@/lib/jobs';
import { SupportCheckNotice } from './support-check-notice';

const checks = (over: Partial<ScriptChecks> = {}): ScriptChecks => ({
  generalKnowledge: false,
  conciseCoverage: false,
  sectionFloorMs: null,
  groupedSections: false,
  support: {
    enabled: true,
    judgedSentences: 119,
    uncheckedSentences: 0,
    removed: [],
    fallbackTopics: [],
  },
  shortfall: null,
  targetFit: null,
  topicSelection: null,
  ...over,
});

describe('SupportCheckNotice - a script shorter than its target', () => {
  it('says why, in minutes and seconds, and that nothing was added to reach the target', () => {
    render(
      <SupportCheckNotice
        longestMs={600_000}
        checks={checks({
          shortfall: { estimatedMs: 152_400, targetMs: 300_000, reason: 'evidence_limited' },
        })}
      />,
    );

    expect(
      screen.getByText('This script runs about 2:32, shorter than your 5:00 target'),
    ).toBeInTheDocument();
    expect(screen.getByText(/nothing was added to reach the target/i)).toBeInTheDocument();
    expect(screen.getByText(/the facts verified from your source/i)).toBeInTheDocument();
  });

  it('talks about the topic, not a source, for a general-knowledge lesson', () => {
    render(
      <SupportCheckNotice
        longestMs={600_000}
        checks={checks({
          generalKnowledge: true,
          support: null,
          shortfall: { estimatedMs: 143_000, targetMs: 240_000, reason: 'evidence_limited' },
        })}
      />,
    );

    expect(screen.getByText(/the facts the lesson can state/i)).toBeInTheDocument();
    expect(screen.getByText(/your topic does not say/i)).toBeInTheDocument();
  });

  it('shows nothing about length when the script is as long as asked', () => {
    render(<SupportCheckNotice longestMs={600_000} checks={checks()} />);

    expect(screen.queryByText(/shorter than your/i)).not.toBeInTheDocument();
  });
});

describe('SupportCheckNotice - a script that is short for another reason', () => {
  it('says the writer left facts unused and that a new version may be longer', () => {
    render(
      <SupportCheckNotice
        longestMs={600_000}
        checks={checks({
          shortfall: { estimatedMs: 123_000, targetMs: 240_000, reason: 'writer_short' },
        })}
      />,
    );

    expect(
      screen.getByText('This script runs about 2:03, shorter than your 4:00 target'),
    ).toBeInTheDocument();
    expect(screen.getByText(/did not use all of the verified facts/i)).toBeInTheDocument();
    expect(screen.queryByText(/nothing was added to reach the target/i)).not.toBeInTheDocument();
  });
});

describe('SupportCheckNotice - concise coverage', () => {
  it('tells the reader that more topics were accepted than fit at standard depth', () => {
    render(
      <SupportCheckNotice
        longestMs={600_000}
        checks={checks({ conciseCoverage: true, sectionFloorMs: 24_000 })}
      />,
    );

    expect(screen.getByText(/covers every topic concisely/i)).toBeInTheDocument();
    expect(screen.getByText(/each topic got a shorter section/i)).toBeInTheDocument();
  });

  it('shows no concise-coverage notice when the generation ran at standard depth', () => {
    render(<SupportCheckNotice longestMs={600_000} checks={checks()} />);

    expect(screen.queryByText(/covers every topic concisely/i)).not.toBeInTheDocument();
  });
});

describe('SupportCheckNotice - what the sentence check took out', () => {
  it('counts only what was lost, says which check took each out, and never counts a restated one', () => {
    render(
      <SupportCheckNotice
        longestMs={600_000}
        checks={checks({
          support: {
            enabled: true,
            judgedSentences: 200,
            uncheckedSentences: 0,
            fallbackTopics: [],
            removed: [
              {
                sentence: 'Taxation rules are crucial for investors.',
                reason: 'adds importance',
                topic: 'Taxation',
                segmentDropped: false,
                restated: false,
                cause: 'judge',
              },
              {
                sentence: 'Clients are onboarded through disclosures.',
                reason: 'the passage cites no verified claim',
                topic: 'Operations',
                segmentDropped: false,
                restated: false,
                cause: 'rule',
              },
              {
                sentence: 'NISM is a leading provider of education.',
                reason: 'adds "leading"',
                topic: 'NISM',
                segmentDropped: false,
                restated: true,
                cause: 'judge',
              },
            ],
          },
        })}
      />,
    );

    expect(
      screen.getByText(
        '2 sentences were taken out: the checks could not match them to your verified claims',
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(/1 the AI judge found no verified claim for/)).toBeInTheDocument();
    expect(screen.getByText(/1 broke the script's own rules/)).toBeInTheDocument();
    expect(screen.getByText(/1 more was not lost/)).toBeInTheDocument();
    expect(screen.getByText('(read out as the verified statement)')).toBeInTheDocument();
    expect(screen.getByText('(taken out: script rule)')).toBeInTheDocument();
  });
});

describe('SupportCheckNotice - a lesson whose topics share sections', () => {
  it('says neighbouring topics share sections and points to the coverage report', () => {
    render(
      <SupportCheckNotice
        longestMs={600_000}
        checks={checks({ conciseCoverage: true, sectionFloorMs: 10_000, groupedSections: true })}
      />,
    );

    expect(screen.getByText('This lesson covers every topic concisely')).toBeInTheDocument();
    expect(screen.getByText(/neighbouring topics share sections/)).toBeInTheDocument();
    expect(screen.getByText(/topic-coverage report/)).toBeInTheDocument();
  });

  it('says how a script well over its target was fitted, and when it could not be', () => {
    // Regression (2026-10-28): a 2-minute, 15-topic lesson came out at 172 s.
    const { rerender } = render(
      <SupportCheckNotice
        longestMs={600_000}
        checks={checks({
          targetFit: {
            targetMs: 120_000,
            beforeMs: 172_000,
            afterMs: 118_000,
            withinTolerance: true,
            removedPassages: 9,
            floorRelaxed: false,
          },
        })}
      />,
    );
    expect(
      screen.getByText(/Shortened from about 2:52 to 1:58 to fit your 2:00 target/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/never a topic.s only explanation or its definition/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Every topic kept a meaningful share/)).toBeInTheDocument();

    rerender(
      <SupportCheckNotice
        longestMs={600_000}
        checks={checks({
          targetFit: {
            targetMs: 60_000,
            beforeMs: 140_000,
            afterMs: 140_000,
            withinTolerance: false,
            removedPassages: 0,
            floorRelaxed: false,
          },
        })}
      />,
    );
    expect(screen.getByText(/longer than your 1:00 target/)).toBeInTheDocument();
    expect(screen.getByText(/down to its last explanation/)).toBeInTheDocument();
  });

  it('says when a topic had to be shortened below a meaningful share to fit', () => {
    render(
      <SupportCheckNotice
        longestMs={600_000}
        checks={checks({
          targetFit: {
            targetMs: 120_000,
            beforeMs: 184_000,
            afterMs: 128_000,
            withinTolerance: true,
            removedPassages: 14,
            floorRelaxed: true,
          },
        })}
      />,
    );
    expect(screen.getByText(/some topics are now explained only briefly/)).toBeInTheDocument();
  });

  it('lists the topics left out to give every topic a real explanation, and the length for all', () => {
    render(
      <SupportCheckNotice
        longestMs={600_000}
        checks={checks({
          topicSelection: {
            accepted: 15,
            selected: 4,
            omitted: ['Aorta', 'Pacemaker'],
            noEvidence: [],
            neededForAllMs: 355_000,
            wordLimited: false,
          },
        })}
      />,
    );
    expect(
      screen.getByText('This lesson explains 4 of your 15 accepted topics'),
    ).toBeInTheDocument();
    expect(screen.getByText(/left out: Aorta, Pacemaker/)).toBeInTheDocument();
    expect(screen.getByText(/at least 5:55/)).toBeInTheDocument();
  });

  it('blames the word limit, not the target, and does not suggest a longer target', () => {
    render(
      <SupportCheckNotice
        longestMs={600_000}
        wordLimit={500}
        checks={checks({
          topicSelection: {
            accepted: 30,
            selected: 12,
            omitted: ['Graphite', 'Hematite'],
            noEvidence: [],
            neededForAllMs: 700_000,
            wordLimited: true,
          },
        })}
      />,
    );
    expect(screen.getByText(/within the word limit/)).toBeInTheDocument();
    expect(screen.getByText(/A longer target cannot help/)).toBeInTheDocument();
    expect(screen.queryByText(/choose a target of at least/)).not.toBeInTheDocument();
  });

  it('does not blame a word limit for a PDF project, even when an old job record says so', () => {
    render(
      <SupportCheckNotice
        longestMs={600_000}
        wordLimit={null}
        checks={checks({
          topicSelection: {
            accepted: 30,
            selected: 12,
            omitted: ['Graphite', 'Hematite'],
            noEvidence: [],
            neededForAllMs: 400_000,
            wordLimited: true,
          },
        })}
      />,
    );
    expect(screen.queryByText(/word limit/)).not.toBeInTheDocument();
    expect(screen.queryByText(/A longer target cannot help/)).not.toBeInTheDocument();
    expect(screen.getByText(/within your target length/)).toBeInTheDocument();
  });

  it('names the accepted topics nothing in the material supports, as not taught', () => {
    render(
      <SupportCheckNotice
        longestMs={600_000}
        checks={checks({
          topicSelection: {
            accepted: 3,
            selected: 2,
            omitted: [],
            noEvidence: ['Quantum tunnelling'],
            neededForAllMs: 79_000,
            wordLimited: false,
          },
        })}
      />,
    );
    expect(
      screen.getByText('This lesson explains 2 of your 3 accepted topics'),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/could be verified for Quantum tunnelling, so it is not taught/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/left out:/)).not.toBeInTheDocument();
  });
});
