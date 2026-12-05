import type { ScriptChecks } from '@/lib/jobs';
import { Alert } from '@/components/ui/feedback';
import { formatTargetDuration } from '@/lib/format';
import { formatClock } from '@/lib/generation-settings';

/*
 * What the server's checks did to this script, said plainly. Two separate things:
 *
 * - A lesson built from a topic alone (no document) rests on the AI's general knowledge. It is
 *   labelled as that, here and in the video's own first sentence; nothing in it was checked.
 * - Every sentence of a document-based script is judged against the verified claims it may rest on
 *   (`narration_support`). A sentence no claim supports is rewritten once and then taken out - or,
 *   when it only paraphrased one claim, read out as that claim instead. The judge is a language
 *   model: it catches reversed causes and invented requirements that a word-overlap check cannot,
 *   and it can still be wrong either way, so this counts only what was actually lost, says which
 *   check took each sentence out, and lists every one, instead of claiming the script is proven.
 */

export function SupportCheckNotice({
  checks,
  longestMs,
  wordLimit = null,
}: {
  checks: ScriptChecks;
  /** The longest video the API will make (`useDurationRange().maxMs`): never a number kept here. */
  longestMs: number;
  /** The script's word limit as the API states it: null for a PDF project (no limit). */
  wordLimit?: number | null;
}) {
  const {
    generalKnowledge,
    support,
    shortfall,
    conciseCoverage,
    sectionFloorMs,
    groupedSections,
    targetFit,
    topicSelection,
  } = checks;
  // A script written for a PDF project before the limit was made Keywords-only may still carry
  // "word limited" in its job record; with no limit now, that history is not shown as a reason.
  const wordLimited = wordLimit !== null && topicSelection?.wordLimited === true;
  const removed = support?.removed ?? [];
  // A sentence read out as the verified statement it paraphrased is not lost; only the rest are.
  const restated = removed.filter((entry) => entry.restated);
  const lost = removed.filter((entry) => !entry.restated);
  const byJudge = lost.filter((entry) => entry.cause === 'judge').length;
  const byRule = lost.filter((entry) => entry.cause === 'rule').length;
  const unchecked = support?.uncheckedSentences ?? 0;

  return (
    <div className="space-y-4" data-testid="support-check-notice">
      {conciseCoverage ? (
        <Alert tone="info" title="This lesson covers every topic concisely">
          {groupedSections ? (
            <>
              You accepted more topics than the target duration has room for as separate sections,
              so neighbouring topics share sections
              {sectionFloorMs !== null
                ? ` (each section at least ${formatTargetDuration(sectionFloorMs)})`
                : ''}
              . The topic-coverage report shows how much of the lesson explains each topic - some
              may be explained only briefly. For a deeper treatment, reject some topics or choose a
              longer target, and write the script again.
            </>
          ) : (
            <>
              You accepted more topics than the target duration has time for at standard depth, so
              each topic got a shorter section
              {sectionFloorMs !== null
                ? ` (about ${formatTargetDuration(sectionFloorMs)} each on average)`
                : ''}
              . Every accepted topic is still covered and still grounded in your verified claims;
              for a longer, deeper treatment of fewer topics, reject some topics or shorten the list
              and write the script again.
            </>
          )}
        </Alert>
      ) : null}
      {generalKnowledge ? (
        <Alert tone="warning" title="This lesson is based on general knowledge, not on a document">
          Nothing in this script was checked against a source: it is what the AI model already knows
          about the topic, written as cautiously as it could. The video says so in its first
          sentence. Read it with a teacher&rsquo;s eye before approving, and check anything you plan
          to rely on.
        </Alert>
      ) : null}

      {topicSelection ? (
        <Alert
          tone="warning"
          title={`This lesson explains ${topicSelection.selected} of your ${topicSelection.accepted} accepted topics`}
        >
          {topicSelection.omitted.length > 0 ? (
            <>
              {wordLimited
                ? 'So that every topic in it gets a real explanation within the word limit, '
                : 'So that every topic in it gets a real explanation within your target length, '}
              {topicSelection.omitted.length === 1
                ? 'one topic was'
                : `${topicSelection.omitted.length} topics were`}{' '}
              left out: {topicSelection.omitted.join(', ')}.{' '}
              {wordLimited
                ? 'A longer target cannot help; they stay in your topic list. Reject the topics you need least, or split the material into more than one project.'
                : topicSelection.neededForAllMs <= longestMs
                  ? `To explain all of them, choose a target of at least ${formatClock(topicSelection.neededForAllMs)}.`
                  : `Even the longest video (${formatClock(longestMs)}) cannot explain all of them; reject the topics you need least, or split the material into more than one project.`}
            </>
          ) : null}
          {topicSelection.noEvidence.length > 0 ? (
            <>
              {topicSelection.omitted.length > 0 ? ' ' : null}
              Nothing in your material could be verified for {topicSelection.noEvidence.join(', ')},
              so {topicSelection.noEvidence.length === 1 ? 'it is' : 'they are'} not taught.
            </>
          ) : null}
        </Alert>
      ) : null}
      {targetFit ? (
        <Alert
          tone={targetFit.withinTolerance ? 'info' : 'warning'}
          title={
            targetFit.withinTolerance
              ? `Shortened from about ${formatClock(targetFit.beforeMs)} to ${formatClock(targetFit.afterMs)} to fit your ${formatClock(targetFit.targetMs)} target`
              : `This script runs about ${formatClock(targetFit.afterMs)}, longer than your ${formatClock(targetFit.targetMs)} target`
          }
        >
          {targetFit.withinTolerance ? (
            <>
              The writer wrote more than the target allows, so {targetFit.removedPassages} passage
              {targetFit.removedPassages === 1 ? ' was' : 's were'} left out - extra explanation,
              never a topic&rsquo;s only explanation or its definition.{' '}
              {targetFit.floorRelaxed
                ? 'To fit, some topics are now explained only briefly; the topic-coverage report shows which.'
                : 'Every topic kept a meaningful share of the narration; the topic-coverage report shows what each kept.'}
            </>
          ) : (
            <>
              Every topic is already down to its last explanation, so nothing more could be left out
              without dropping a topic. For a shorter video, reject some topics or choose a longer
              target.
            </>
          )}
        </Alert>
      ) : null}
      {shortfall ? (
        <Alert
          tone="info"
          title={`This script runs about ${formatClock(shortfall.estimatedMs)}, shorter than your ${formatClock(shortfall.targetMs)} target`}
        >
          {shortfall.reason === 'evidence_limited' ? (
            <>
              {generalKnowledge
                ? 'The facts the lesson can state'
                : 'The facts verified from your source'}{' '}
              carry about this much narration. Asking the writer for more would have meant repeating
              them or adding things your {generalKnowledge ? 'topic' : 'source'} does not say, so
              nothing was added to reach the target. For a longer lesson, add more source material,
              add keywords for more detail, or choose a shorter target.
            </>
          ) : (
            <>
              The writer did not use all of the verified facts there are, so a new version may come
              out longer. Choose &ldquo;Write a new version&rdquo; to try again, or a shorter
              target. Nothing unsupported was added to reach the length.
            </>
          )}
        </Alert>
      ) : null}

      {support && support.fallbackTopics.length > 0 ? (
        <Alert tone="warning" title="Some topics are read out from their claims as they stand">
          The writer could not produce wording your claims support for{' '}
          {support.fallbackTopics.map((topic) => `"${topic}"`).join(', ')}, so those sections state
          the verified claims themselves, plainly. They are short and fully sourced; add source
          material or edit the section if you want more.
        </Alert>
      ) : null}

      {!generalKnowledge && support && (support.enabled || support.removed.length > 0) ? (
        <Alert
          tone={lost.length > 0 || unchecked > 0 ? 'info' : 'success'}
          title={
            lost.length > 0
              ? `${lost.length} ${lost.length === 1 ? 'sentence was' : 'sentences were'} taken out: the checks could not match ${lost.length === 1 ? 'it' : 'them'} to your verified claims`
              : 'Every sentence was checked against your verified claims'
          }
        >
          {support.enabled ? (
            <p>
              {support.judgedSentences} sentences were each judged against the claims verified from
              your source. This is an AI judge, stricter than a word check but not a proof: it can
              still miss an error or flag a fair sentence, so read what it took out below.
              {unchecked > 0
                ? ` ${unchecked} could not be judged and were kept; read those with care.`
                : ''}
            </p>
          ) : (
            <p>
              These were taken out because they added a figure or a name your claims do not contain.
            </p>
          )}
          {lost.length > 0 && (byJudge > 0 || byRule > 0) ? (
            <p className="mt-2">
              {byJudge > 0
                ? `${byJudge} the AI judge found no verified claim for - most often an opinion such as "this is crucial", or a detail your document does not state. `
                : ''}
              {byRule > 0
                ? `${byRule} broke the script's own rules: cited no verified claim, or named a figure or a name no claim contains.`
                : ''}
            </p>
          ) : null}
          {restated.length > 0 ? (
            <p className="mt-2">
              {restated.length} more {restated.length === 1 ? 'was' : 'were'} not lost:{' '}
              {restated.length === 1 ? 'it is' : 'they are'} read out as the verified statement{' '}
              {restated.length === 1 ? 'it' : 'they'} paraphrased.
            </p>
          ) : null}
          {removed.length > 0 ? (
            <details className="mt-3">
              <summary className="cursor-pointer font-semibold text-ink-950">
                See every sentence and why
              </summary>
              <ul className="mt-2 space-y-2">
                {removed.map((entry, index) => (
                  <li key={index} className="rounded-md border border-line bg-white/70 p-3">
                    <p className="text-ink-800">
                      &ldquo;{entry.sentence}&rdquo;{' '}
                      <span className="text-[12px] font-medium text-ink-500">
                        {entry.restated
                          ? '(read out as the verified statement)'
                          : entry.cause === 'rule'
                            ? '(taken out: script rule)'
                            : entry.cause === 'judge'
                              ? '(taken out: AI judge)'
                              : '(taken out)'}
                      </span>
                    </p>
                    <p className="mt-1 text-[13px] text-ink-500">
                      {entry.topic ? `${entry.topic} · ` : ''}
                      {entry.reason}
                      {entry.segmentDropped
                        ? ' · the rest of that passage was too short to keep'
                        : ''}
                    </p>
                  </li>
                ))}
              </ul>
            </details>
          ) : null}
        </Alert>
      ) : null}
    </div>
  );
}
