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
 *   (`narration_support`). A sentence no claim supports is rewritten once and then taken out. The
 *   judge is a language model: it catches reversed causes and invented requirements that a
 *   word-overlap check cannot, and it can still be wrong either way, so this says what it removed
 *   and how many sentences it could not judge instead of claiming the script is proven.
 */

export function SupportCheckNotice({ checks }: { checks: ScriptChecks }) {
  const { generalKnowledge, support, shortfall, conciseCoverage, sectionFloorMs } = checks;
  const removed = support?.removed ?? [];
  const unchecked = support?.uncheckedSentences ?? 0;

  return (
    <div className="space-y-4" data-testid="support-check-notice">
      {conciseCoverage ? (
        <Alert tone="info" title="This lesson covers every topic concisely">
          You accepted more topics than the target duration has time for at standard depth, so
          each topic got a shorter section
          {sectionFloorMs !== null
            ? ` (about ${formatTargetDuration(sectionFloorMs)} each on average)`
            : ''}
          . Every accepted topic is still covered and still grounded in your verified claims; for
          a longer, deeper treatment of fewer topics, reject some topics or shorten the list and
          write the script again.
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
          tone={removed.length > 0 || unchecked > 0 ? 'info' : 'success'}
          title={
            removed.length > 0
              ? `${removed.length} ${removed.length === 1 ? 'sentence was' : 'sentences were'} removed because your document does not support ${removed.length === 1 ? 'it' : 'them'}`
              : 'Every sentence was checked against your verified claims'
          }
        >
          {support.enabled ? (
            <p>
              {support.judgedSentences} sentences were each judged against the claims verified from
              your source. This is an AI judge, stricter than a word check but not a proof: it can
              still miss an error or flag a fair sentence.
              {unchecked > 0
                ? ` ${unchecked} could not be judged and were kept; read those with care.`
                : ''}
            </p>
          ) : (
            <p>
              These were taken out because they added a figure or a name your claims do not contain.
            </p>
          )}
          {removed.length > 0 ? (
            <details className="mt-3">
              <summary className="cursor-pointer font-semibold text-ink-950">
                See what was removed
              </summary>
              <ul className="mt-2 space-y-2">
                {removed.map((entry, index) => (
                  <li key={index} className="rounded-md border border-line bg-white/70 p-3">
                    <p className="text-ink-800">&ldquo;{entry.sentence}&rdquo;</p>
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
