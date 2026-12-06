/**
 * A throwaway mock of the EduToon API for UI QA. Test tooling only: it is never part of a build
 * and nothing in the app imports it.
 *
 *   node test-support/mock-api/server.ts                # port 8787, a handful of projects
 *   MOCK_SCENARIO=empty  node test-support/mock-api/server.ts   # a brand-new account
 *   MOCK_SCENARIO=errors node test-support/mock-api/server.ts   # every /v1 call fails with a 500
 *
 * It mimics the real API's shapes (see packages/contracts/openapi.json) and rules that matter to
 * the UI: bearer token required, Idempotency-Key required on writes, `{ error: { code, message } }`
 * failures, jobs that move queued -> running -> succeeded, and "no supported claims" refusing a
 * script. The sample content is fixture text written for these checks, not product data.
 */
import { createServer, type IncomingMessage, type ServerResponse } from 'node:http';
import { randomUUID } from 'node:crypto';
import { createReadStream, existsSync, statSync } from 'node:fs';

const PORT = Number(process.env.MOCK_API_PORT ?? 8787);
const ORIGIN = process.env.MOCK_ALLOWED_ORIGIN ?? 'http://localhost:3000';
const LATENCY_MS = Number(process.env.MOCK_LATENCY_MS ?? 250);
const SCENARIO = process.env.MOCK_SCENARIO ?? 'default';
/** Seconds a job stays queued, then running, before it finishes. */
const QUEUE_S = Number(process.env.MOCK_QUEUE_S ?? 4);
const RUN_S = Number(process.env.MOCK_RUN_S ?? 10);

type Row = Record<string, unknown> & { id: string };
const now = () => new Date().toISOString();
const ago = (ms: number) => new Date(Date.now() - ms).toISOString();
const MIN = 60_000;
const uuid = () => randomUUID();

const OWNER = uuid();

/** A real, valid, silent 16-bit PCM mono WAV of the given duration - so the QA player shows a
 * genuine, correct-length audio element rather than a broken one. */
function silentWav(durationMs: number): Buffer {
  const sampleRate = 22050;
  const frames = Math.max(1, Math.round((durationMs / 1000) * sampleRate));
  const dataSize = frames * 2; // 16-bit mono
  const buf = Buffer.alloc(44 + dataSize);
  buf.write('RIFF', 0);
  buf.writeUInt32LE(36 + dataSize, 4);
  buf.write('WAVE', 8);
  buf.write('fmt ', 12);
  buf.writeUInt32LE(16, 16);
  buf.writeUInt16LE(1, 20); // PCM
  buf.writeUInt16LE(1, 22); // mono
  buf.writeUInt32LE(sampleRate, 24);
  buf.writeUInt32LE(sampleRate * 2, 28); // byte rate
  buf.writeUInt16LE(2, 32); // block align
  buf.writeUInt16LE(16, 34); // bits per sample
  buf.write('data', 36);
  buf.writeUInt32LE(dataSize, 40);
  return buf; // PCM samples left zeroed = silence
}

// --- state --------------------------------------------------------------------------------

const projects: Row[] = [];
const sources: Row[] = [];
const chunks: Row[] = [];
const topics: Row[] = [];
const jobs: Row[] = [];
const scripts: Row[] = [];
const segments: Row[] = [];
const segmentAudio: Row[] = [];
const scenes: Row[] = [];

// Unless `MOCK_VISUALS=0`, the storyboard job also makes an illustrated scene per section, cycling through
// every kind of visual the video can draw (and the two ways a scene can be drawn as text), so the
// storyboard panel can be looked at - including at phone width - with each of them.
const VISUAL_SCENES: { template: string; content: Record<string, unknown> }[] = [
  {
    template: 'labelled_diagram',
    content: {
      illustration: {
        description: 'How a leaf makes sugar',
        visual: {
          type: 'process_flow',
          title: 'How a leaf makes sugar',
          nodes: [
            { label: 'Light is absorbed', detail: 'by chlorophyll' },
            { label: 'Water is split' },
            { label: 'Sugar is built', detail: 'from carbon dioxide' },
            { label: 'Oxygen is released' },
          ],
        },
      },
    },
  },
  {
    template: 'full_bleed_illustration',
    content: {
      illustration: {
        description: 'The food chain',
        visual: {
          type: 'cycle',
          title: 'The food chain',
          nodes: [
            { label: 'Sunlight' },
            { label: 'Plants grow' },
            { label: 'Animals eat plants' },
            { label: 'Food returns to soil' },
          ],
        },
      },
      caption: 'Energy moves round in a loop',
    },
  },
  {
    template: 'labelled_diagram',
    content: {
      illustration: {
        description: 'Parts of a plant',
        visual: {
          type: 'hierarchy',
          title: 'Parts of a plant',
          nodes: [
            { label: 'Plants' },
            { label: 'Leaves', parent: 0 },
            { label: 'Roots', parent: 0 },
            { label: 'Stomata', parent: 1 },
            { label: 'Chlorophyll', parent: 1 },
          ],
        },
      },
    },
  },
  {
    template: 'full_bleed_illustration',
    content: {
      illustration: {
        description: 'Light and growth',
        visual: {
          type: 'comparison',
          relation: 'versus',
          title: 'A plant with and without light',
          columns: [
            { heading: 'With light', points: ['Makes sugar', 'Grows well', 'Stays green'] },
            {
              heading: 'Without light',
              points: ['Makes no sugar', 'Weakens slowly', 'Turns pale'],
            },
          ],
        },
      },
    },
  },
  {
    template: 'split_text_illustration',
    content: {
      text: 'A plant is built in layers.',
      illustration: {
        description: 'A plant',
        visual: {
          type: 'labelled_components',
          form: 'layers',
          subject: 'A plant',
          parts: [{ label: 'Leaves' }, { label: 'Stem' }, { label: 'Roots' }],
        },
      },
    },
  },
  {
    template: 'labelled_diagram',
    content: {
      illustration: { description: 'The parts of a leaf', subject_labels: ['Leaf parts'] },
      labels: [
        { text: 'Blade', position: 'top' },
        { text: 'Veins', position: 'left' },
      ],
    },
  },
  {
    template: 'full_bleed_illustration',
    content: {
      illustration: { description: 'A loop', visual_dropped: true },
      caption: 'A loop needs more steps',
    },
  },
];
const claims: Row[] = [];
/** Idempotency: `${method} ${path} ${key}` -> the first response. */
const replays = new Map<string, { status: number; body: unknown }>();

function project(over: Partial<Row>): Row {
  const row: Row = {
    id: uuid(),
    owner_id: OWNER,
    title: 'Untitled',
    description: null,
    source_type: 'pdf',
    status: 'draft',
    language: 'en-IN',
    orientation: 'horizontal',
    target_duration_ms: 5 * MIN,
    instructions: null,
    instructions_notes: [],
    created_at: ago(2 * 86_400_000),
    updated_at: ago(2 * 86_400_000),
    ...over,
  };
  projects.push(row);
  return row;
}

function source(projectId: string, name: string, pages: number, over: Partial<Row> = {}): Row {
  const row: Row = {
    id: uuid(),
    project_id: projectId,
    uploader_id: OWNER,
    kind: 'pdf',
    original_filename: name,
    content_type: 'application/pdf',
    byte_size: 2_412_000,
    checksum_sha256: randomUUID().replaceAll('-', ''),
    page_count: pages,
    status: 'parsed',
    extraction_method: 'text',
    ocr_page_count: null,
    created_at: ago(2 * 86_400_000),
    updated_at: ago(2 * 86_400_000),
    ...over,
  };
  sources.push(row);
  return row;
}

function job(projectId: string, kind: string, status: string, over: Partial<Row> = {}): Row {
  const row: Row = {
    id: uuid(),
    project_id: projectId,
    kind,
    status,
    priority: 0,
    attempts: status === 'queued' ? 0 : 1,
    max_attempts: 1,
    payload: {},
    result: null,
    error: null,
    scheduled_at: now(),
    started_at: null,
    finished_at: null,
    created_at: now(),
    updated_at: now(),
    ...over,
  };
  jobs.unshift(row);
  return row;
}

function topic(
  projectId: string,
  title: string,
  over: Partial<Row> & { pages?: [number, number][]; chunkIds?: string[]; sourceId?: string } = {},
): Row {
  const { pages, chunkIds, sourceId, ...rest } = over;
  const parentId = (rest.parent_id as string | null | undefined) ?? null;
  const siblings = topics.filter((t) => t.project_id === projectId && t.parent_id === parentId);
  const row: Row = {
    id: uuid(),
    project_id: projectId,
    parent_id: parentId,
    title,
    summary: null,
    keywords: [],
    position: siblings.length,
    depth: parentId ? (topics.find((t) => t.id === parentId)?.depth as number) + 1 : 0,
    status: 'proposed',
    origin: 'source',
    evidence: (pages ?? []).map(([from, to], i) => ({
      source_chunk_id: chunkIds?.[i] ?? uuid(),
      source_id: sourceId ?? uuid(),
      page_from: from,
      page_to: to,
    })),
    created_at: ago(86_400_000),
    updated_at: ago(86_400_000),
    ...rest,
  };
  topics.push(row);
  return row;
}

// Sample passages for the evidence panel. Fixture text for these checks.
const PASSAGES = [
  'A computer network is a collection of interconnected computers and devices that can communicate and share resources with one another. Networks are classified by their size and purpose: a personal area network connects devices within a few metres, a local area network covers a building, and a wide area network spans cities or countries.',
  'The OSI reference model divides network communication into seven layers: physical, data link, network, transport, session, presentation and application. Each layer provides services to the layer above it and relies on the layer below, which allows protocols at different layers to be designed and replaced independently.',
  'The TCP/IP model has four layers: link, internet, transport and application. The internet layer uses IP addresses to deliver packets between hosts, while the transport layer provides either reliable, ordered delivery through TCP or lightweight delivery through UDP.',
  'A switch forwards frames between devices on the same network using MAC addresses, learning which port each address is reachable through. A router connects different networks and forwards packets between them by consulting a routing table built from routing protocols or static entries.',
];

function seedNetworks(): Row {
  const p = project({
    title: 'Computer Networks Fundamentals',
    updated_at: ago(2 * 3_600_000),
  });
  const s = source(p.id, 'computer_networks_notes.pdf', 42);
  const ch = PASSAGES.map((content, i) => {
    const row: Row = {
      id: uuid(),
      source_id: s.id,
      project_id: p.id,
      chunk_index: i,
      page_from: 4 + i * 9,
      page_to: 8 + i * 9,
      content,
      token_count: 80,
      created_at: ago(86_400_000),
      updated_at: ago(86_400_000),
    };
    chunks.push(row);
    return row;
  });
  const cid = (i: number) => ch[i]!.id;
  const t = (title: string, over: Parameters<typeof topic>[2] = {}) =>
    topic(p.id, title, { sourceId: s.id, ...over });

  const intro = t('Introduction', {
    status: 'accepted',
    summary:
      'What a computer network is, why networks matter, and how they are classified by size and purpose.',
    keywords: ['computer network', 'PAN', 'LAN', 'WAN'],
    pages: [[4, 8]],
    chunkIds: [cid(0)],
  });
  t('Types of networks', {
    parent_id: intro.id,
    status: 'accepted',
    summary: 'Personal, local, metropolitan and wide area networks compared.',
    pages: [[5, 6]],
    chunkIds: [cid(0)],
  });
  t('History and evolution', {
    parent_id: intro.id,
    summary: 'How networking grew from ARPANET to the modern internet.',
    pages: [[7, 8]],
    chunkIds: [cid(0)],
  });
  const models = t('Network models', {
    status: 'accepted',
    summary: 'The layered models used to describe and design network communication.',
    keywords: ['OSI', 'TCP/IP', 'layers'],
    pages: [[13, 17]],
    chunkIds: [cid(1)],
  });
  t('The OSI model', {
    parent_id: models.id,
    status: 'accepted',
    summary: 'Seven layers, from physical signalling to applications.',
    pages: [[13, 15]],
    chunkIds: [cid(1)],
  });
  t('The TCP/IP model', {
    parent_id: models.id,
    status: 'accepted',
    summary: 'The four-layer model the internet actually runs on.',
    pages: [[15, 17]],
    chunkIds: [cid(2)],
  });
  const devices = t('Network devices', {
    summary: 'The hardware that moves data between machines.',
    keywords: ['switch', 'router'],
    pages: [[22, 26]],
    chunkIds: [cid(3)],
  });
  t('Switches and routers', {
    parent_id: devices.id,
    summary: 'How frames and packets are forwarded.',
    pages: [[23, 25]],
    chunkIds: [cid(3)],
  });
  t('Firewalls', {
    parent_id: devices.id,
    origin: 'suggested',
    summary: 'A common security device. Suggested to round out the outline.',
  });
  t('Network security basics', { origin: 'user', status: 'accepted' });

  job(p.id, 'build_evidence', 'succeeded', {
    created_at: ago(86_400_000),
    finished_at: ago(86_400_000),
  });
  job(p.id, 'extract_topics', 'succeeded', {
    created_at: ago(86_300_000),
    result: { mode: 'pdf', topic_count: 10, chunks_total: 4, chunks_used: 4, truncated: false },
  });
  const sc = script(p.id, 'approved', 6 * MIN);
  const titles = [
    'Introduction',
    'Types of networks',
    'The OSI model',
    'The TCP/IP model',
    'Switches and routers',
    'Wrapping up',
  ];
  titles.forEach((title, i) => {
    const tp = topics.find((x) => x.project_id === p.id && x.title === title);
    segment(
      sc.id,
      i,
      tp?.id ?? null,
      i === 5
        ? 'To bring it together: networks let devices share resources, and layered models keep that communication organised. In the next lesson we look at how addresses are assigned.'
        : `${PASSAGES[i % PASSAGES.length]}\n\nThat is the key idea for this section: ${title.toLowerCase()} is easiest to understand as a set of small, well-defined responsibilities.`,
      [
        {
          claim_text: PASSAGES[i % PASSAGES.length]!.split('. ')[0]! + '.',
          status: 'supported',
          rationale: 'This sentence appears, in substance, on the cited page of your document.',
        },
      ],
    );
  });
  return p;
}

function script(projectId: string, status: string, estimated: number | null): Row {
  const row: Row = {
    id: uuid(),
    project_id: projectId,
    status,
    llm_model: 'claude-sonnet-5',
    estimated_duration_ms: estimated,
    measured_duration_ms: null,
    created_at: ago(3_600_000),
    updated_at: ago(3_000_000),
  };
  scripts.unshift(row);
  return row;
}

// Piper has no genuine Indian-English voice (see apps/api/README.md, "Text-to-speech"): en-IN
// mirrors that real limitation here too, rather than a mock that quietly does better than the
// real system.
const EN_GB_VOICE = 'en_GB-cori-medium';
const voiceForLanguage = (language: string) => ({
  voiceModel: EN_GB_VOICE,
  isTemporarySubstitute: language === 'en-IN',
});

function readySegmentAudio(seg: Row, projectLanguage: string): Row {
  const { voiceModel, isTemporarySubstitute } = voiceForLanguage(projectLanguage);
  const measured = Math.round((seg.estimated_duration_ms as number) * (0.9 + Math.random() * 0.2));
  const row: Row = {
    id: uuid(),
    script_segment_id: seg.id,
    status: 'ready',
    format: 'wav',
    sample_rate: 22050,
    channels: 1,
    measured_duration_ms: measured,
    voice_model: voiceModel,
    is_temporary_voice_substitute: isTemporarySubstitute,
    error: null,
    updated_at: now(),
  };
  segmentAudio.push(row);
  return row;
}

function segment(
  scriptId: string,
  index: number,
  topicId: string | null,
  text: string,
  cited: Partial<Row>[],
): Row {
  const row: Row = {
    id: uuid(),
    script_id: scriptId,
    segment_index: index,
    narration_text: text,
    estimated_duration_ms: 55_000 + index * 6_000,
    topic_id: topicId,
    created_at: ago(3_000_000),
    claims: cited.map((c) => ({ id: uuid(), created_at: ago(3_000_000), rationale: null, ...c })),
  };
  segments.push(row);
  return row;
}

function seedDefault() {
  seedNetworks();

  // Keywords project with an extraction that is running right now.
  const ml = project({
    title: 'Machine Learning Basics',
    source_type: 'topic',
    updated_at: ago(30 * MIN),
    target_duration_ms: 10 * MIN,
    language: 'en-GB',
  });
  ['Supervised learning', 'Neural networks', 'Overfitting'].forEach((k) =>
    topic(ml.id, k, { origin: 'user', status: 'accepted' }),
  );
  job(ml.id, 'extract_topics', 'running', {
    created_at: ago(40_000),
    started_at: ago(28_000),
    payload: { hold: true },
  });

  // Topics reviewed, no verified claims yet: the honest "verification required" path.
  const db = project({
    title: 'Databases Primer',
    updated_at: ago(5 * 3_600_000),
    orientation: 'vertical',
    target_duration_ms: 3 * MIN,
  });
  const dbs = source(db.id, 'databases_primer.pdf', 18, { created_at: ago(6 * 3_600_000) });
  topic(db.id, 'Relational model', {
    sourceId: dbs.id,
    pages: [[2, 4]],
    summary: 'Tables, rows and keys.',
    status: 'accepted',
  });
  topic(db.id, 'SQL basics', {
    sourceId: dbs.id,
    pages: [[6, 9]],
    summary: 'Querying and changing data.',
  });
  job(db.id, 'extract_topics', 'succeeded', {
    created_at: ago(5 * 3_600_000),
    result: { mode: 'pdf', topic_count: 2, chunks_total: 6, chunks_used: 6, truncated: false },
  });

  // A failed extraction, with the API's own plain-language reason.
  const dsa = project({ title: 'Data Structures and Algorithms', updated_at: ago(4 * 86_400_000) });
  source(dsa.id, 'dsa_lecture_notes.pdf', 120);
  job(dsa.id, 'extract_topics', 'failed', {
    created_at: ago(4 * 86_400_000),
    error: 'The model is busy right now. Please try again in a few minutes.',
  });

  // A script generation in progress, mid-topic - the progress card's dynamic label.
  const gen = project({
    title: 'Cell Biology',
    updated_at: ago(2 * MIN),
    target_duration_ms: 8 * MIN,
  });
  const gensrc = source(gen.id, 'cell_biology.pdf', 30, { created_at: ago(2 * 3_600_000) });
  topic(gen.id, 'The cell membrane', {
    sourceId: gensrc.id,
    pages: [[3, 6]],
    summary: 'Structure and function of the membrane.',
    status: 'accepted',
  });
  topic(gen.id, 'Mitochondria', {
    sourceId: gensrc.id,
    pages: [[10, 13]],
    summary: "The cell's powerhouse.",
    status: 'accepted',
  });
  const genScript = script(gen.id, 'pending', null);
  job(gen.id, 'generate_script', 'running', {
    created_at: ago(45_000),
    started_at: ago(40_000),
    payload: {
      hold: true,
      script_id: genScript.id,
      project_id: gen.id,
      topic_ids: [],
      progress: {
        stage: 'generating_topic',
        topic_index: 1,
        topic_count: 2,
        topic_title: 'Mitochondria',
        updated_at: now(),
      },
    },
  });

  // Nothing added yet.
  project({ title: 'Operating Systems', updated_at: ago(10 * MIN), created_at: ago(10 * MIN) });
}

// --- behaviour ---------------------------------------------------------------------------

const outline = [
  ['Overview', 'What the subject is and why it matters.', [[2, 5]]],
  ['Core ideas', 'The central concepts, one at a time.', [[6, 14]]],
  ['Worked examples', 'How the ideas are used in practice.', [[15, 22]]],
] as const;

function finishExtraction(job_: Row) {
  const projectId = job_.project_id as string;
  const src = sources.find((s) => s.project_id === projectId);
  const replace = (job_.payload as { replace?: boolean }).replace === true;
  if (replace) {
    for (let i = topics.length - 1; i >= 0; i--) {
      if (topics[i]!.project_id === projectId && topics[i]!.origin !== 'user') topics.splice(i, 1);
    }
  }
  for (const [title, summary, pages] of outline) {
    const parent = topic(projectId, title, {
      summary,
      sourceId: src?.id as string | undefined,
      pages: src ? (pages as unknown as [number, number][]) : [],
      origin: src ? 'source' : 'suggested',
    });
    topic(projectId, `${title}: key terms`, {
      parent_id: parent.id,
      sourceId: src?.id as string | undefined,
      pages: src ? [pages[0] as unknown as [number, number]] : [],
      origin: src ? 'source' : 'suggested',
    });
  }
  job_.status = 'succeeded';
  job_.finished_at = now();
  job_.result = {
    mode: src ? 'pdf' : 'keywords',
    topic_count: topics.filter((t) => t.project_id === projectId).length,
    chunks_total: 6,
    chunks_used: 6,
    truncated: false,
  };
}

/** Topics that count as accepted for claim extraction - a topic counts only if it and every
 * ancestor is accepted, mirroring `domain.topic_tree.accepted_topics`. */
function eligibleAcceptedTopics(projectId: string): Row[] {
  const acceptedIds = new Set<string>();
  const result: Row[] = [];
  for (const t of topics.filter((x) => x.project_id === projectId)) {
    const parentId = t.parent_id as string | null;
    const parentCounts = parentId === null || acceptedIds.has(parentId);
    if (t.status === 'accepted' && parentCounts) {
      acceptedIds.add(t.id);
      result.push(t);
    }
  }
  return result;
}

const CLAIM_TEMPLATES: [string, string, string][] = [
  [
    '{title} plays the role described in your source material.',
    'supported',
    'Found on the cited pages of your document.',
  ],
  [
    '{title} was first standardised in 1969.',
    'unsupported',
    'No indexed source material supports this statement.',
  ],
];

function finishClaimExtraction(job_: Row) {
  const projectId = job_.project_id as string;
  const replace = (job_.payload as { replace?: boolean }).replace === true;
  const eligible = eligibleAcceptedTopics(projectId);
  let processed = 0;
  let skipped = 0;
  let candidatesGenerated = 0;
  let claimsVerified = 0;
  const byStatus: Record<string, number> = {};

  for (const t of eligible) {
    const already = claims.some((c) => c.topic_id === t.id);
    if (already && !replace) {
      skipped += 1;
      continue;
    }
    if (already && replace) {
      for (let i = claims.length - 1; i >= 0; i--) {
        if (claims[i]!.topic_id === t.id) claims.splice(i, 1);
      }
    }
    processed += 1;
    // A claim the source backs cites the passages its topic was drawn from, best match first.
    const evidence = (t.evidence ?? []) as { source_chunk_id: string }[];
    for (const [template, status, rationale] of CLAIM_TEMPLATES) {
      candidatesGenerated += 1;
      const backed = status === 'supported' || status === 'partially_supported';
      claims.push({
        id: uuid(),
        project_id: projectId,
        claim_text: template.replace('{title}', t.title as string),
        status,
        rationale,
        embedding_model: 'mock',
        llm_model: 'mock',
        topic_id: t.id,
        created_at: now(),
        citations: backed
          ? evidence.map((passage, i) => ({
              id: uuid(),
              source_chunk_id: passage.source_chunk_id,
              similarity: Math.max(0.5, 0.91 - i * 0.07),
              created_at: now(),
            }))
          : [],
      });
      claimsVerified += 1;
      byStatus[status] = (byStatus[status] ?? 0) + 1;
    }
  }

  job_.status = 'succeeded';
  job_.finished_at = now();
  job_.result = {
    topics_eligible: eligible.length,
    topics_processed: processed,
    topics_skipped_already_extracted: skipped,
    topics_failed: 0,
    candidates_generated: candidatesGenerated,
    claims_verified: claimsVerified,
    claims_by_status: byStatus,
    failures: [],
    replace,
  };
}

function advance(job_: Row) {
  if (job_.kind === 'render_video') return advanceRender(job_);
  // A job seeded with `hold` stays exactly as it is, so the in-progress screens can be inspected.
  if ((job_.payload as { hold?: boolean }).hold) return;
  const age = (Date.now() - Date.parse(job_.created_at as string)) / 1000;
  if (job_.status === 'queued' && age > QUEUE_S) {
    job_.status = 'running';
    job_.started_at = now();
  }
  if (job_.status === 'running' && age > QUEUE_S + RUN_S) {
    if (job_.kind === 'extract_topics') finishExtraction(job_);
    if (job_.kind === 'extract_claims') finishClaimExtraction(job_);
    if (job_.kind === 'generate_script') {
      const sc = scripts.find((s) => s.id === (job_.payload as { script_id: string }).script_id);
      if (sc) {
        sc.status = 'draft';
        sc.estimated_duration_ms = 5 * MIN;
        sc.updated_at = now();
        const chosen = topics
          .filter((t) => t.project_id === job_.project_id && t.status !== 'rejected')
          .slice(0, 4);
        chosen.forEach((t, i) =>
          segment(
            sc.id,
            i,
            t.id,
            `${t.title}. ${(t.summary as string | null) ?? 'This section covers the topic in the words of your source.'}\n\nWe will take it step by step so each idea is clear before we move on.`,
            [
              {
                claim_text: `${t.title} is covered in the source material.`,
                status: 'supported',
                rationale: 'Found on the cited pages of your document.',
              },
            ],
          ),
        );
      }
      job_.status = 'succeeded';
      job_.finished_at = now();
    }
    if (job_.kind === 'synthesise_voice') {
      const sc = scripts.find((s) => s.id === (job_.payload as { script_id: string }).script_id);
      const p = projects.find((x) => x.id === job_.project_id);
      if (sc && p) {
        const segs = segments
          .filter((s) => s.script_id === sc.id)
          .sort((x, y) => (x.segment_index as number) - (y.segment_index as number));
        for (let i = segmentAudio.length - 1; i >= 0; i--) {
          if (segs.some((s) => s.id === segmentAudio[i]!.script_segment_id))
            segmentAudio.splice(i, 1);
        }
        const created = segs.map((seg) => readySegmentAudio(seg, p.language as string));
        sc.measured_duration_ms = created.reduce(
          (total, a) => total + (a.measured_duration_ms as number),
          0,
        );
        sc.updated_at = now();
      }
      job_.status = 'succeeded';
      job_.finished_at = now();
      job_.result = {
        script_id: (job_.payload as { script_id: string }).script_id,
        segment_count: segments.filter((s) => s.script_id === sc?.id).length,
        ready_segment_count: segments.filter((s) => s.script_id === sc?.id).length,
        failed_segment_ids: [],
        measured_duration_ms: sc?.measured_duration_ms ?? null,
      };
    }
    if (job_.kind === 'generate_storyboard') {
      const sc = scripts.find((s) => s.id === (job_.payload as { script_id: string }).script_id);
      const segs = segments
        .filter((s) => s.script_id === sc?.id)
        .sort((x, y) => (x.segment_index as number) - (y.segment_index as number));
      for (let i = scenes.length - 1; i >= 0; i--) {
        if (segs.some((s) => s.id === scenes[i]!.script_segment_id)) scenes.splice(i, 1);
      }
      let cursor = 0;
      let ready = 0;
      for (const seg of segs) {
        const audio = segmentAudio.find((a) => a.script_segment_id === seg.id);
        const durationMs = (audio?.measured_duration_ms as number | undefined) ?? 0;
        if (audio?.status === 'ready' && durationMs > 0) {
          const topicTitle = topics.find((t) => t.id === seg.topic_id)?.title as string | undefined;
          const title = topicTitle ?? `Section ${(seg.segment_index as number) + 1}`;
          // With MOCK_VISUALS a section gets a second, illustrated scene; the two tile its narration.
          const illustrated =
            process.env.MOCK_VISUALS !== '0'
              ? VISUAL_SCENES[(seg.segment_index as number) % VISUAL_SCENES.length]
              : undefined;
          const firstMs = illustrated ? Math.floor(durationMs / 2) : durationMs;
          scenes.push({
            id: uuid(),
            script_segment_id: seg.id,
            scene_index: 0,
            start_ms: cursor,
            duration_ms: firstMs,
            template: 'title_card',
            content: { title },
            reviewer_flag: false,
            updated_at: now(),
          });
          if (illustrated) {
            scenes.push({
              id: uuid(),
              script_segment_id: seg.id,
              scene_index: 1,
              start_ms: cursor + firstMs,
              duration_ms: durationMs - firstMs,
              template: illustrated.template,
              content: illustrated.content,
              reviewer_flag: false,
              updated_at: now(),
            });
          }
          ready += 1;
        }
        cursor += durationMs;
      }
      job_.status = 'succeeded';
      job_.finished_at = now();
      job_.result = {
        script_id: sc?.id ?? null,
        segment_count: segs.length,
        ready_segment_count: ready,
        failed_segment_ids: [],
        outcome: ready === segs.length ? 'complete' : 'succeeded_with_failures',
        provider_calls: ready,
      };
    }
  }
}

let forceTimingsNotFinal = false;

function tick() {
  jobs.filter((j) => j.status === 'queued' || j.status === 'running').forEach(advance);
}

// --- rendering (Phase 10) -----------------------------------------------------------------
//
// A small model of the real API's render behaviour, enough to look at every state of the video
// panel: scenes are "ready" once a render has made a chunk for their current content, "stale" if
// they changed since the last video, "failed" after a failed job. `MOCK_RENDER_FAIL=1` makes the
// first render of each shape fail on its last scene; `MOCK_RENDER_VIDEO=/path/to.mp4` is served
// as the finished video (any real MP4, with Range support).

const RENDER_FAIL = process.env.MOCK_RENDER_FAIL === '1';
const RENDER_VIDEO = process.env.MOCK_RENDER_VIDEO ?? '';
const renderedHashes = new Map<string, Set<string>>();
const lastOutputs = new Map<
  string,
  { hashes: Map<string, string>; at: string; durationMs: number }
>();
const failedOnce = new Set<string>();

const renderConfig = (scriptId: string, orientation: string, quality: string) =>
  `${scriptId}|${orientation}|${quality}`;

interface RenderScene {
  segment: Row;
  scene: Row;
  hash: string;
  count: number;
}

function renderScenesOf(scriptId: string): RenderScene[] {
  const segs = segments
    .filter((sg) => sg.script_id === scriptId)
    .sort((x, y) => (x.segment_index as number) - (y.segment_index as number));
  const out: RenderScene[] = [];
  for (const segment of segs) {
    const own = scenes
      .filter((sn) => sn.script_segment_id === segment.id)
      .sort((x, y) => (x.scene_index as number) - (y.scene_index as number));
    for (const scene of own) {
      out.push({
        segment,
        scene,
        hash: `${scene.id}:${JSON.stringify(scene.content)}:${String(scene.duration_ms)}`,
        count: own.length,
      });
    }
  }
  return out;
}

function renderSize(orientation: string, quality: string): [number, number] {
  const full: [number, number] = orientation === 'vertical' ? [1080, 1920] : [1920, 1080];
  const k = quality === 'low' ? 0.5 : 1;
  return [full[0] * k, full[1] * k];
}

function renderBlocker(sc: Row, list: RenderScene[]): string | null {
  if (sc.status !== 'approved')
    return `Only an approved script can be rendered; this one is '${String(sc.status)}'.`;
  if (sc.measured_duration_ms == null)
    return "This script's narration is not fully recorded yet - narrate every section before rendering.";
  const segCount = segments.filter((sg) => sg.script_id === sc.id).length;
  if (list.length === 0 || new Set(list.map((l) => l.segment.id)).size < segCount)
    return 'The storyboard is incomplete: some sections still need scenes. Generate the storyboard first.';
  return null;
}

function latestRenderJob(pid: string): Row | undefined {
  return jobs
    .filter((j) => j.project_id === pid && j.kind === 'render_video')
    .sort((x, y) => Date.parse(y.created_at as string) - Date.parse(x.created_at as string))[0];
}

function renderStatusBody(pid: string, sc: Row, orientation: string, quality: string) {
  const list = renderScenesOf(sc.id);
  const blocker = renderBlocker(sc, list);
  const config = renderConfig(sc.id, orientation, quality);
  const have = renderedHashes.get(config) ?? new Set<string>();
  const last = lastOutputs.get(config);
  const latest = latestRenderJob(pid);
  const failedHashes = new Set<string>(
    latest?.status === 'failed' && Array.isArray((latest.result as Row | null)?.failed_chunk_hashes)
      ? ((latest.result as Row).failed_chunk_hashes as string[])
      : [],
  );
  const sceneBodies = blocker
    ? []
    : list.map((l, position) => {
        const lastHash = last?.hashes.get(`${l.segment.id}:${String(l.scene.scene_index)}`);
        const ready = have.has(l.hash);
        const state =
          failedHashes.has(l.hash) && !ready
            ? 'failed'
            : ready
              ? 'ready'
              : lastHash !== undefined && lastHash !== l.hash
                ? 'stale'
                : 'needs_render';
        return {
          position,
          segment_id: l.segment.id,
          segment_index: l.segment.segment_index,
          scene_index: l.scene.scene_index,
          scene_count: l.count,
          template: l.scene.template,
          start_ms: l.scene.start_ms,
          duration_ms: l.scene.duration_ms,
          state,
        };
      });
  const count = (state: string) => sceneBodies.filter((x) => x.state === state).length;
  const isCurrent =
    !blocker && !!last && sceneBodies.length > 0 && sceneBodies.every((x) => x.state === 'ready');
  const totalMs = list.reduce((sum, l) => sum + (l.scene.duration_ms as number), 0);
  const [w, h] = renderSize(orientation, quality);
  const unique = new Set(list.map((l) => l.hash));
  const toRender = [...unique].filter((x) => !have.has(x)).length;
  return {
    script: sc,
    orientation,
    quality,
    job: latest ?? null,
    progress: (latest?.payload as Row | undefined)?.progress ?? null,
    blockers: blocker ? [blocker] : [],
    scenes: sceneBodies,
    ready_count: count('ready'),
    needs_render_count: count('needs_render'),
    stale_count: count('stale'),
    failed_count: count('failed'),
    output: last
      ? {
          orientation,
          quality,
          width: w,
          height: h,
          fps: 30,
          duration_ms: last.durationMs,
          byte_size: 1_400_000,
          encoder: 'libx264',
          renderer_version: 'pillow-ffmpeg/1',
          created_at: last.at,
          updated_at: last.at,
          is_current: isCurrent,
        }
      : null,
    output_is_current: isCurrent,
    estimate: blocker
      ? null
      : {
          chunk_count: list.length,
          unique_chunk_count: unique.size,
          chunks_reusable: unique.size - toRender,
          chunks_to_render: toRender,
          total_ms: totalMs,
          width: w,
          height: h,
          fps: 30,
          estimated_output_bytes: Math.round(
            (totalMs / 1000) * (quality === 'low' ? 40_000 : 150_000),
          ),
          required_free_bytes: 50_000_000,
        },
    total_ms: blocker ? null : totalMs,
    is_complete: isCurrent,
  };
}

function advanceRender(job_: Row) {
  const payload = job_.payload as {
    script_id: string;
    orientation: string;
    quality: string;
    hold?: boolean;
  };
  if (payload.hold) return;
  const age = (Date.now() - Date.parse(job_.created_at as string)) / 1000;
  const config = renderConfig(payload.script_id, payload.orientation, payload.quality);
  const list = renderScenesOf(payload.script_id);
  const have = renderedHashes.get(config) ?? new Set<string>();
  const todo = list.filter(
    (l, i) => !have.has(l.hash) && list.findIndex((x) => x.hash === l.hash) === i,
  );
  const uniqueTotal = new Set(list.map((l) => l.hash)).size;
  if (job_.status === 'queued' && age > QUEUE_S) {
    job_.status = 'running';
    job_.started_at = now();
  }
  if (job_.status === 'running') {
    const runAge = age - QUEUE_S;
    const done = Math.min(todo.length, Math.floor((runAge / RUN_S) * todo.length));
    const current = todo[Math.min(done, todo.length - 1)];
    job_.payload = {
      ...payload,
      progress: {
        stage: 'rendering',
        chunks_total: uniqueTotal,
        chunks_reused: uniqueTotal - todo.length,
        chunks_to_render: todo.length,
        chunks_done: done,
        chunks_complete: uniqueTotal - todo.length + done,
        segment_index: current ? (current.segment.segment_index as number) : null,
        segment_count: segments.filter((sg) => sg.script_id === payload.script_id).length,
        scene_index: current ? (current.scene.scene_index as number) : null,
        scene_count: current ? current.count : null,
        percent: Math.round((100 * done) / (todo.length + 1)),
        eta_seconds: done >= 2 ? Math.max(0, Math.round(RUN_S - runAge)) : null,
        updated_at: now(),
      },
    };
  }
  if (job_.status === 'running' && age > QUEUE_S + RUN_S) {
    const failNow = RENDER_FAIL && !failedOnce.has(config) && todo.length > 0;
    const made = failNow ? todo.slice(0, -1) : todo;
    const set = renderedHashes.get(config) ?? new Set<string>();
    for (const l of made) set.add(l.hash);
    renderedHashes.set(config, set);
    job_.finished_at = now();
    if (failNow) {
      failedOnce.add(config);
      const bad = todo[todo.length - 1]!;
      job_.status = 'failed';
      job_.error =
        '1 render section needs another attempt. Everything already rendered is kept - try again to finish.';
      job_.result = { outcome: 'chunks_failed', failed_chunk_hashes: [bad.hash] };
      return;
    }
    const hashes = new Map<string, string>();
    for (const l of list) hashes.set(`${l.segment.id}:${String(l.scene.scene_index)}`, l.hash);
    lastOutputs.set(config, {
      hashes,
      at: now(),
      durationMs: list.reduce((sum, l) => sum + (l.scene.duration_ms as number), 0),
    });
    job_.status = 'succeeded';
    job_.result = { outcome: 'complete', chunk_total: uniqueTotal };
  }
}

function serveVideo(req: IncomingMessage, res: ServerResponse): boolean {
  if (!RENDER_VIDEO || !existsSync(RENDER_VIDEO)) return false;
  const size = statSync(RENDER_VIDEO).size;
  const range = /^bytes=(\d*)-(\d*)$/.exec(String(req.headers.range ?? ''));
  const headers: Record<string, string> = {
    'Access-Control-Allow-Origin': ORIGIN,
    'Access-Control-Allow-Credentials': 'true',
    'Content-Type': 'video/mp4',
    'Accept-Ranges': 'bytes',
  };
  if (range) {
    const start = range[1] ? Number(range[1]) : size - Number(range[2]);
    const end = range[1] && range[2] ? Number(range[2]) : size - 1;
    res.writeHead(206, {
      ...headers,
      'Content-Range': `bytes ${start}-${end}/${size}`,
      'Content-Length': String(end - start + 1),
    });
    createReadStream(RENDER_VIDEO, { start, end }).pipe(res);
  } else {
    res.writeHead(200, { ...headers, 'Content-Length': String(size) });
    createReadStream(RENDER_VIDEO).pipe(res);
  }
  return true;
}

// --- http --------------------------------------------------------------------------------

function send(res: ServerResponse, status: number, body?: unknown) {
  res.writeHead(status, {
    'Access-Control-Allow-Origin': ORIGIN,
    'Access-Control-Allow-Credentials': 'true',
    'Access-Control-Allow-Headers': 'authorization, content-type, idempotency-key',
    'Access-Control-Allow-Methods': 'GET, POST, PATCH, DELETE, OPTIONS',
    'Access-Control-Expose-Headers': 'X-Request-Id',
    'X-Request-Id': randomUUID(),
    ...(body === undefined ? {} : { 'Content-Type': 'application/json' }),
  });
  res.end(body === undefined ? undefined : JSON.stringify(body));
}

const fail = (res: ServerResponse, status: number, code: string, message: string) =>
  send(res, status, { error: { code, message } });

async function readBody(req: IncomingMessage): Promise<Buffer> {
  const parts: Buffer[] = [];
  for await (const part of req) parts.push(part as Buffer);
  return Buffer.concat(parts);
}

const page = (items: Row[]) => ({ items, next_cursor: null });

async function route(req: IncomingMessage, res: ServerResponse) {
  const url = new URL(req.url ?? '/', 'http://mock');
  const method = req.method ?? 'GET';
  const path = url.pathname;

  if (method === 'OPTIONS') return send(res, 204);
  if (path === '/health') return send(res, 200, { status: 'ok', mock: true });
  if (path === '/__mock/timings-not-final' && method === 'POST') {
    // Test tooling: make the storyboard report timings_authoritative=false (as while narration
    // is stale or being made), so the "Timings update when narration finishes" banner shows.
    const body = JSON.parse((await readBody(req)).toString() || '{}') as { value?: boolean };
    forceTimingsNotFinal = body.value ?? true;
    return send(res, 200, { forceTimingsNotFinal });
  }
  if (path === '/__mock/edit-scene' && method === 'POST') {
    // Test tooling: change one scene's content, as if it had been edited, so the video panel can
    // be looked at with a stale scene.
    const body = JSON.parse((await readBody(req)).toString() || '{}') as {
      index?: number;
      title?: string;
    };
    const target = scenes[body.index ?? 0];
    if (!target) return fail(res, 404, 'not_found', 'No such scene.');
    target.content = { ...(target.content as Row), title: body.title ?? 'Edited title' };
    return send(res, 200, { edited: target.id });
  }
  if (!path.startsWith('/v1/')) return fail(res, 404, 'not_found', 'Not found.');
  if (!req.headers.authorization?.startsWith('Bearer '))
    return fail(res, 401, 'unauthorized', 'Missing Authorization header.');
  if (SCENARIO === 'errors')
    return fail(res, 500, 'internal_error', 'An unexpected error occurred.');

  tick();

  const mutating = method === 'POST' || method === 'PATCH' || method === 'DELETE';
  const key = req.headers['idempotency-key'];
  if (mutating && (typeof key !== 'string' || key.length < 1 || key.length > 255)) {
    return send(res, 422, {
      error: {
        code: 'VALIDATION_ERROR',
        message: 'Request validation failed.',
        details: {
          field_errors: [
            { path: 'header.idempotency-key', message: 'Field required', type: 'missing' },
          ],
        },
      },
    });
  }
  const replayKey = `${method} ${path} ${String(key)}`;
  if (mutating && replays.has(replayKey)) {
    const first = replays.get(replayKey)!;
    return send(res, first.status, first.body);
  }
  const done = (status: number, body?: unknown) => {
    if (mutating && status < 400) replays.set(replayKey, { status, body });
    send(res, status, body);
  };

  const m = (pattern: RegExp) => path.match(pattern);
  let hit: RegExpMatchArray | null;

  // --- rendering (Phase 10) ---
  if ((hit = m(/^\/v1\/projects\/([^/]+)\/render\/progress$/)) && method === 'GET') {
    const pid = hit[1]!;
    if (!projects.some((x) => x.id === pid))
      return fail(res, 404, 'not_found', `Project ${pid} not found.`);
    const latest = latestRenderJob(pid);
    return send(res, 200, {
      job: latest ?? null,
      progress: (latest?.payload as Row | undefined)?.progress ?? null,
    });
  }
  if ((hit = m(/^\/v1\/projects\/([^/]+)\/scripts\/([^/]+)\/render(\/video)?$/))) {
    const [, pid, sid, video] = hit as unknown as [string, string, string, string | undefined];
    if (!projects.some((x) => x.id === pid))
      return fail(res, 404, 'not_found', `Project ${pid} not found.`);
    const sc = scripts.find((s) => s.id === sid && s.project_id === pid);
    if (!sc) return fail(res, 404, 'not_found', `Script ${sid} not found.`);
    if (method === 'POST' && !video) {
      const body = JSON.parse((await readBody(req)).toString() || '{}') as Row;
      const unknown = Object.keys(body).filter((k) => k !== 'orientation' && k !== 'quality');
      if (
        unknown.length ||
        !['horizontal', 'vertical'].includes(String(body.orientation)) ||
        !['low', 'high'].includes(String(body.quality))
      )
        return send(res, 422, {
          error: { code: 'VALIDATION_ERROR', message: 'Request validation failed.' },
        });
      const active = jobs.some(
        (j) =>
          j.project_id === pid &&
          j.kind === 'render_video' &&
          (j.status === 'queued' || j.status === 'running'),
      );
      if (active)
        return fail(
          res,
          409,
          'conflict',
          'A video render is already queued or running for this project; wait for it to finish.',
        );
      const blocker = renderBlocker(sc, renderScenesOf(sc.id));
      if (blocker) {
        const conflict = blocker.startsWith('Only');
        return send(res, conflict ? 409 : 400, {
          error: { code: conflict ? 'conflict' : 'validation_error', message: blocker },
        });
      }
      const status = renderStatusBody(pid, sc, String(body.orientation), String(body.quality));
      const j = job(pid, 'render_video', 'queued', {
        payload: {
          script_id: sc.id,
          project_id: pid,
          orientation: body.orientation,
          quality: body.quality,
          estimate: status.estimate,
        },
      });
      projects.find((x) => x.id === pid)!.updated_at = now();
      return done(202, { job: j, estimate: status.estimate });
    }
    if (method === 'GET' && video) {
      const config = renderConfig(
        sc.id,
        String(url.searchParams.get('orientation')),
        String(url.searchParams.get('quality')),
      );
      if (!lastOutputs.has(config) || !serveVideo(req, res))
        return fail(res, 404, 'not_found', 'No rendered video is available for this script yet.');
      return;
    }
    if (method === 'GET') {
      const orientation = url.searchParams.get('orientation');
      const quality = url.searchParams.get('quality');
      if (
        !['horizontal', 'vertical'].includes(String(orientation)) ||
        !['low', 'high'].includes(String(quality))
      )
        return send(res, 422, {
          error: { code: 'VALIDATION_ERROR', message: 'Request validation failed.' },
        });
      return send(res, 200, renderStatusBody(pid, sc, orientation!, quality!));
    }
  }
  if ((hit = m(/^\/v1\/projects\/([^/]+)\/render\/retry$/)) && method === 'POST') {
    const pid = hit[1]!;
    if (!projects.some((x) => x.id === pid))
      return fail(res, 404, 'not_found', `Project ${pid} not found.`);
    const latest = latestRenderJob(pid);
    if (!latest || latest.status !== 'failed')
      return fail(res, 409, 'conflict', 'There is no failed render to retry.');
    const p = latest.payload as Row;
    const j = job(pid, 'render_video', 'queued', { payload: { ...p, progress: undefined } });
    projects.find((x) => x.id === pid)!.updated_at = now();
    return done(202, { job: j, estimate: p.estimate ?? null });
  }

  // Five path segments (project/scripts/id/segments/id/audio) - outside the generic resource
  // regex below, which only captures two - so it is matched here first.
  if (
    (hit = m(/^\/v1\/projects\/([^/]+)\/scripts\/([^/]+)\/segments\/([^/]+)\/audio$/)) &&
    method === 'GET'
  ) {
    const [, pid, sid, segId] = hit as unknown as [string, string, string, string];
    const p = projects.find((x) => x.id === pid);
    if (!p) return fail(res, 404, 'not_found', `Project ${pid} not found.`);
    const sc = scripts.find((s) => s.id === sid && s.project_id === pid);
    if (!sc) return fail(res, 404, 'not_found', `Script ${sid} not found.`);
    const audio = segmentAudio.find((a) => a.script_segment_id === segId);
    if (!audio || audio.status !== 'ready')
      return fail(res, 404, 'not_found', `Audio for segment ${segId} not found.`);
    const wav = silentWav((audio.measured_duration_ms as number) ?? 1000);
    res.writeHead(200, {
      'Access-Control-Allow-Origin': ORIGIN,
      'Access-Control-Allow-Credentials': 'true',
      'Content-Type': 'audio/wav',
      'Content-Length': String(wav.length),
      'Accept-Ranges': 'bytes',
    });
    return res.end(wav);
  }

  // The limits the real API reports (`GET /v1/limits`): the shipped 1:00 to 10:00 policy.
  if (path === '/v1/limits' && method === 'GET')
    return send(res, 200, { min_target_duration_ms: 60_000, max_target_duration_ms: 600_000 });

  if (path === '/v1/projects' && method === 'GET')
    return send(
      res,
      200,
      page(
        [...projects].sort(
          (a, b) => Date.parse(b.updated_at as string) - Date.parse(a.updated_at as string),
        ),
      ),
    );
  if (path === '/v1/projects' && method === 'POST') {
    const body = JSON.parse((await readBody(req)).toString() || '{}') as Partial<Row>;
    if (typeof body.title !== 'string' || body.title.trim() === '')
      return send(res, 422, {
        error: { code: 'VALIDATION_ERROR', message: 'Request validation failed.' },
      });
    const p = project({
      title: body.title,
      source_type: body.source_type as string,
      instructions: (body.instructions as string | undefined) ?? null,
      language: body.language ?? 'en-IN',
      orientation: body.orientation ?? 'horizontal',
      target_duration_ms: (body.target_duration_ms as number) ?? 5 * MIN,
      created_at: now(),
      updated_at: now(),
    });
    return done(201, p);
  }

  if ((hit = m(/^\/v1\/projects\/([^/]+)$/))) {
    const p = projects.find((x) => x.id === hit![1]);
    if (!p) return fail(res, 404, 'not_found', `Project ${hit[1]} not found.`);
    if (method === 'GET') return send(res, 200, p);
    if (method === 'PATCH') {
      Object.assign(p, JSON.parse((await readBody(req)).toString() || '{}'), { updated_at: now() });
      return done(200, p);
    }
    if (method === 'DELETE') {
      projects.splice(projects.indexOf(p), 1);
      return done(204);
    }
  }

  if (
    (hit = m(
      /^\/v1\/projects\/([^/]+)\/(sources|topics|jobs|scripts|claim-verifications)(?:\/([^/]+))?(?:\/([^/]+))?$/,
    ))
  ) {
    const [, pid, resource, a, b] = hit as unknown as [string, string, string, string?, string?];
    const p = projects.find((x) => x.id === pid);
    if (!p) return fail(res, 404, 'not_found', `Project ${pid} not found.`);
    const touch = () => (p.updated_at = now());

    if (resource === 'sources') {
      if (method === 'GET' && !a)
        return send(res, 200, page(sources.filter((s) => s.project_id === pid).reverse()));
      if (method === 'GET' && b === 'chunks')
        return send(res, 200, { items: chunks.filter((c) => c.source_id === a) });
      if (method === 'POST' && a === 'text' && !b) {
        // Pasted text as a `text` project's source (`domain.pasted_text`: 300 to 200,000 characters).
        const { title, text } = JSON.parse((await readBody(req)).toString() || '{}') as {
          title?: string | null;
          text?: string;
        };
        const length = (text ?? '').replace(/\s+/g, ' ').trim().length;
        if (length < 300 || length > 200_000)
          return fail(
            res,
            422,
            'validation_error',
            length < 300
              ? `The pasted text is too short: ${length} characters, and at least 300 are needed to check a video against.`
              : `The pasted text is too long: ${length} characters, and the limit is 200000. Paste the parts you need.`,
          );
        const s = source(pid, (title ?? '').trim() || 'Pasted text', 1, {
          kind: 'text',
          content_type: 'text/plain',
          page_count: null,
          created_at: now(),
          updated_at: now(),
          byte_size: (text ?? '').length,
        });
        touch();
        return done(201, s);
      }
      if (method === 'POST' && !a) {
        const raw = (await readBody(req)).toString('latin1');
        const name = /filename="([^"]+)"/.exec(raw)?.[1] ?? 'upload.pdf';
        if (!raw.includes('%PDF'))
          return send(res, 422, {
            error: { code: 'VALIDATION_ERROR', message: 'Request validation failed.' },
          });
        const s = source(pid, name, 24, {
          created_at: now(),
          updated_at: now(),
          byte_size: raw.length,
        });
        touch();
        return done(201, s);
      }
    }

    if (resource === 'topics') {
      if (method === 'GET' && !a)
        return send(res, 200, { items: topics.filter((t) => t.project_id === pid) });
      if (method === 'POST' && !a) {
        const { keywords } = JSON.parse((await readBody(req)).toString() || '{}') as {
          keywords: string[];
        };
        if (
          jobs.some(
            (j) =>
              j.project_id === pid &&
              j.kind === 'extract_topics' &&
              (j.status === 'queued' || j.status === 'running'),
          )
        )
          return fail(
            res,
            409,
            'conflict',
            'Topic extraction is already queued or running for this project; wait for it to finish.',
          );
        const made = keywords.map((k) =>
          topic(pid, k, {
            origin: 'user',
            status: 'accepted',
            created_at: now(),
            updated_at: now(),
          }),
        );
        touch();
        return done(201, { items: made });
      }
      if (method === 'POST' && a === 'extraction') {
        const body = JSON.parse((await readBody(req)).toString() || '{}') as { replace?: boolean };
        if (
          jobs.some(
            (j) =>
              j.project_id === pid &&
              j.kind === 'extract_topics' &&
              (j.status === 'queued' || j.status === 'running'),
          )
        )
          return fail(
            res,
            409,
            'conflict',
            'Topic extraction is already queued or running for this project; wait for it to finish.',
          );
        if (!body.replace && topics.some((t) => t.project_id === pid && t.origin !== 'user'))
          return fail(
            res,
            409,
            'conflict',
            'Topics have already been extracted for this project. Run the extraction again with replace to overwrite the derived topics (your own topics are kept).',
          );
        if (!sources.some((s) => s.project_id === pid) && !topics.some((t) => t.project_id === pid))
          return fail(
            res,
            400,
            'validation_error',
            'There is nothing to extract topics from yet. Upload a PDF or add keywords first.',
          );
        const j = job(pid, 'extract_topics', 'queued', {
          payload: { project_id: pid, replace: body.replace === true },
        });
        touch();
        return done(202, j);
      }
      if (method === 'PATCH' && a) {
        const t = topics.find((x) => x.id === a && x.project_id === pid);
        if (!t) return fail(res, 404, 'not_found', `Topic ${a} not found.`);
        const patch = JSON.parse((await readBody(req)).toString() || '{}') as Partial<Row>;
        if (
          ('title' in patch || 'summary' in patch) &&
          jobs.some(
            (j) =>
              j.project_id === pid &&
              j.kind === 'extract_topics' &&
              (j.status === 'queued' || j.status === 'running'),
          )
        )
          return fail(
            res,
            409,
            'conflict',
            'Topic extraction is running; wait for it to finish before changing wording.',
          );
        Object.assign(t, patch, { updated_at: now() });
        touch();
        return done(200, t);
      }
    }

    if (resource === 'jobs' && method === 'GET')
      return send(res, 200, page(jobs.filter((j) => j.project_id === pid)));

    if (resource === 'claim-verifications') {
      if (method === 'GET' && !a) {
        // MOCK_WITH_CLAIMS=1 pretends a project has one verified claim, so script generation can be tried.
        const withClaim =
          process.env.MOCK_WITH_CLAIMS === '1'
            ? [
                {
                  id: uuid(),
                  project_id: pid,
                  claim_text: 'A sample verified claim.',
                  status: 'supported',
                  rationale: null,
                  embedding_model: 'mock',
                  llm_model: 'mock',
                  topic_id: null,
                  created_at: now(),
                  citations: [],
                },
              ]
            : [];
        return send(
          res,
          200,
          page([...claims.filter((c) => c.project_id === pid), ...withClaim] as Row[]),
        );
      }
      if (method === 'POST' && a === 'extraction') {
        const body = JSON.parse((await readBody(req)).toString() || '{}') as { replace?: boolean };
        if (
          jobs.some(
            (j) =>
              j.project_id === pid &&
              j.kind === 'extract_claims' &&
              (j.status === 'queued' || j.status === 'running'),
          )
        )
          return fail(
            res,
            409,
            'conflict',
            'Claim extraction is already queued or running for this project; wait for it to finish.',
          );
        if (eligibleAcceptedTopics(pid).length === 0)
          return fail(
            res,
            400,
            'validation_error',
            'There are no accepted topics to extract claims from. Accept at least one topic first.',
          );
        const j = job(pid, 'extract_claims', 'queued', {
          payload: { project_id: pid, replace: body.replace === true },
        });
        touch();
        return done(202, j);
      }
    }

    if (resource === 'scripts') {
      const mine = scripts.filter((s) => s.project_id === pid);

      if (a && b === 'synthesis') {
        const sc = mine.find((s) => s.id === a);
        if (!sc) return fail(res, 404, 'not_found', `Script ${a} not found.`);
        if (method === 'POST') {
          if (sc.status !== 'approved')
            return fail(
              res,
              409,
              'conflict',
              `Only an approved script can be synthesised; this one is '${sc.status}'.`,
            );
          if (
            jobs.some(
              (j) =>
                j.project_id === pid &&
                j.kind === 'synthesise_voice' &&
                (j.status === 'queued' || j.status === 'running'),
            )
          )
            return fail(
              res,
              409,
              'conflict',
              'Synthesis is already queued or running for this project; wait for it to finish.',
            );
          const j = job(pid, 'synthesise_voice', 'queued', {
            payload: { script_id: sc.id, project_id: pid },
          });
          touch();
          return done(202, j);
        }
        if (method === 'GET') {
          const latest = jobs
            .filter((j) => j.project_id === pid && j.kind === 'synthesise_voice')
            .sort(
              (x, y) => Date.parse(y.created_at as string) - Date.parse(x.created_at as string),
            )[0];
          const segs = segments
            .filter((s) => s.script_id === sc.id)
            .sort((x, y) => (x.segment_index as number) - (y.segment_index as number));
          return send(res, 200, {
            script: sc,
            job: latest ?? null,
            segments: segs.map((seg) => ({
              id: seg.id,
              segment_index: seg.segment_index,
              estimated_duration_ms: seg.estimated_duration_ms,
              audio: segmentAudio.find((au) => au.script_segment_id === seg.id) ?? null,
            })),
          });
        }
      }

      if (a && b === 'coverage' && method === 'GET') {
        // The topic-coverage report, derived from the mock's own topics and segments: a topic is
        // "concise" when a segment is filed under it, "missing" when accepted and none is, and
        // "excluded" when not accepted - the same classes the real API computes from claims.
        const sc = mine.find((s) => s.id === a);
        if (!sc) return fail(res, 404, 'not_found', `Script ${a} not found.`);
        const segs = segments.filter((s) => s.script_id === sc.id);
        const rows = topics
          .filter((t) => t.project_id === pid)
          .map((t) => {
            const own = segs.filter((s) => s.topic_id === t.id);
            const narration = own.reduce((sum, s) => sum + (s.estimated_duration_ms as number), 0);
            const coverage =
              t.status !== 'accepted' ? 'excluded' : own.length > 0 ? 'concise' : 'missing';
            return {
              topic_id: t.id,
              title: t.title,
              depth: t.depth ?? 0,
              status: t.status,
              coverage,
              claims_given: own.length,
              claims_narrated: own.length,
              narration_ms: narration,
              definition_available: false,
              definition_narrated: false,
              segment_indexes: own.map((s) => s.segment_index),
              scene_count: 0,
              rendered: false,
              reasons: coverage === 'missing' ? ['Nothing in the script is about this topic.'] : [],
              off_topic_segment_indexes: [],
              below_minimum: false,
            };
          });
        const counts = {
          full: 0,
          concise: 0,
          insufficient: 0,
          missing: 0,
          excluded: 0,
          omitted: 0,
          no_evidence: 0,
        };
        for (const row of rows) counts[row.coverage as keyof typeof counts] += 1;
        return send(res, 200, {
          script_id: sc.id,
          complete: false,
          inventory_count: rows.length,
          lesson_topic_count: rows.length - counts.excluded,
          counts,
          narration_ms: segs.reduce((sum, s) => sum + (s.estimated_duration_ms as number), 0),
          rendered_output: false,
          output_duration_ms: null,
          grouped_sections: false,
          concise_coverage: false,
          min_topic_ms: 0,
          below_minimum_count: 0,
          coverage_repairs: [],
          inventory_source: {
            windows: 1,
            chars_read: null,
            chars_total: null,
            truncated: false,
            front_matter_set_aside: [],
          },
          topics: rows,
          off_topic: [],
          concept_mismatches: [],
          word_count: segs.reduce(
            (sum, s) =>
              sum +
              String(s.narration_text)
                .split(/[\s\u00a0\ufeff]+/)
                .filter(Boolean).length,
            0,
          ),
          word_limit: 500,
          over_word_limit: false,
          word_limit_truncated: false,
          conclusion_present: false,
          topics_covered: counts.full + counts.concise,
          topics_omitted: counts.omitted,
          topics_omitted_for_word_limit: [],
        });
      }

      if (a && b === 'storyboard') {
        const sc = mine.find((s) => s.id === a);
        if (!sc) return fail(res, 404, 'not_found', `Script ${a} not found.`);
        const segs = segments
          .filter((s) => s.script_id === sc.id)
          .sort((x, y) => (x.segment_index as number) - (y.segment_index as number));
        const readySegs = segs.filter(
          (seg) => segmentAudio.find((au) => au.script_segment_id === seg.id)?.status === 'ready',
        );
        if (method === 'POST') {
          if (sc.status !== 'approved')
            return fail(
              res,
              409,
              'conflict',
              `Only an approved script can get a storyboard; this one is '${sc.status}'.`,
            );
          if (sc.measured_duration_ms == null)
            return send(res, 400, {
              error: {
                code: 'validation_error',
                message:
                  "This script's narration is not fully synthesised yet - every segment needs " +
                  'ready audio before a storyboard can be generated.',
              },
            });
          if (
            jobs.some(
              (j) =>
                j.project_id === pid &&
                j.kind === 'generate_storyboard' &&
                (j.status === 'queued' || j.status === 'running'),
            )
          )
            return fail(
              res,
              409,
              'conflict',
              'Storyboard generation is already queued or running for this project; wait for it to finish.',
            );
          const estimated = readySegs.length;
          const j = job(pid, 'generate_storyboard', 'queued', {
            payload: { script_id: sc.id, project_id: pid, estimated_provider_calls: estimated },
          });
          touch();
          return done(202, { job: j, estimated_provider_calls: estimated });
        }
        if (method === 'GET') {
          const latest = jobs
            .filter((j) => j.project_id === pid && j.kind === 'generate_storyboard')
            .sort(
              (x, y) => Date.parse(y.created_at as string) - Date.parse(x.created_at as string),
            )[0];
          // Positions are computed on read from the current narration (never the stored start_ms),
          // exactly as the API does: a segment starts where the previous one's audio ends.
          let cursor = 0;
          const segmentBodies = segs.map((seg) => {
            const audio = segmentAudio.find((au) => au.script_segment_id === seg.id);
            const segScenes = scenes
              .filter((sn) => sn.script_segment_id === seg.id)
              .sort((x, y) => (x.scene_index as number) - (y.scene_index as number));
            const isReady = segScenes.length > 0;
            const audioMs =
              audio?.status === 'ready' ? ((audio.measured_duration_ms as number | null) ?? 0) : 0;
            let offset = cursor;
            const positioned = segScenes.map((sn) => {
              const at = offset;
              offset += sn.duration_ms as number;
              return { ...sn, start_ms: at };
            });
            cursor +=
              audioMs > 0
                ? audioMs
                : segScenes.reduce((n, sn) => n + (sn.duration_ms as number), 0);
            return {
              id: seg.id,
              segment_index: seg.segment_index,
              expected_scene_count: audio?.status === 'ready' ? 1 : 0,
              audio_measured_duration_ms: (audio?.measured_duration_ms as number | null) ?? null,
              is_stale: false,
              is_ready: isReady,
              scenes: positioned,
            };
          });
          const narrationInFlight = jobs.some(
            (j) =>
              j.project_id === pid &&
              j.kind === 'synthesise_voice' &&
              (j.status === 'queued' || j.status === 'running'),
          );
          const readyCount = segmentBodies.filter((s) => s.is_ready).length;
          const notReady = segmentBodies.filter((s) => !s.is_ready).map((s) => s.id);
          return send(res, 200, {
            script: sc,
            job: latest ?? null,
            segments: segmentBodies,
            ready_segment_count: readyCount,
            not_ready_segment_ids: notReady,
            is_complete: notReady.length === 0,
            timings_authoritative:
              !forceTimingsNotFinal && !narrationInFlight && notReady.length === 0,
            dropped_visual_count: scenes.filter(
              (sn) =>
                segs.some((seg) => seg.id === sn.script_segment_id) &&
                (sn.content as { illustration?: { visual_dropped?: unknown } }).illustration
                  ?.visual_dropped === true,
            ).length,
            estimated_provider_calls:
              (latest?.payload as { estimated_provider_calls?: number } | undefined)
                ?.estimated_provider_calls ?? readySegs.length,
            actual_provider_calls:
              (latest?.result as { provider_calls?: number } | null)?.provider_calls ?? null,
          });
        }
      }

      if (method === 'GET' && !a) return send(res, 200, page(mine));
      if (method === 'GET' && a && !b) {
        const sc = mine.find((s) => s.id === a);
        if (!sc) return fail(res, 404, 'not_found', `Script ${a} not found.`);
        return send(res, 200, {
          ...sc,
          segments: segments
            .filter((s) => s.script_id === sc.id)
            .sort((x, y) => (x.segment_index as number) - (y.segment_index as number)),
        });
      }
      if (method === 'POST' && !a) {
        if (
          process.env.MOCK_WITH_CLAIMS !== '1' &&
          !mine.some((s) => s.status === 'approved' || s.status === 'draft') &&
          !claims.some((c) => c.project_id === pid && c.status === 'supported')
        )
          return fail(
            res,
            400,
            'validation_error',
            'This project has no supported claims yet - verify some source material before generating a script.',
          );
        mine
          .filter((s) => ['pending', 'draft', 'approved'].includes(s.status as string))
          .forEach((s) => (s.status = 'superseded'));
        const sc = script(pid, 'pending', null);
        sc.created_at = now();
        job(pid, 'generate_script', 'queued', { payload: { script_id: sc.id, project_id: pid } });
        touch();
        return done(202, sc);
      }
      if (method === 'POST' && a && b === 'approval') {
        const sc = mine.find((s) => s.id === a);
        if (!sc) return fail(res, 404, 'not_found', `Script ${a} not found.`);
        if (sc.status !== 'draft')
          return fail(res, 409, 'conflict', 'Only a draft script can be approved.');
        sc.status = 'approved';
        sc.updated_at = now();
        touch();
        return done(200, sc);
      }
    }
  }

  return fail(res, 404, 'not_found', 'Not found.');
}

if (SCENARIO !== 'empty') seedDefault();

createServer((req, res) => {
  const delay = req.method === 'OPTIONS' ? 0 : LATENCY_MS;
  setTimeout(() => {
    route(req, res).catch((error) => {
      console.error(error);
      fail(res, 500, 'internal_error', 'An unexpected error occurred.');
    });
  }, delay);
}).listen(PORT, () => {
  console.log(
    `Mock EduToon API on http://localhost:${PORT}  (scenario: ${SCENARIO}, latency ${LATENCY_MS} ms)`,
  );
});
