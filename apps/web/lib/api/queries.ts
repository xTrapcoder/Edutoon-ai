'use client';

import {
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type UseMutationOptions,
} from '@tanstack/react-query';
import { useEffect, useMemo, useRef } from 'react';
import type {
  Job,
  Orientation,
  Project,
  ProjectCreateRequest,
  ProjectUpdateRequest,
  RenderQuality,
  Script,
  Topic,
  TopicDecisionsRequest,
  TopicUpdateRequest,
} from '@edutoon/contracts';
import { durationRangeFrom, type DurationRange } from '@/lib/generation-settings';
import { isActiveJob } from '@/lib/jobs';
import { exceedsWordLimit } from '@/lib/script-limit';
import {
  derivePipeline,
  pickRenderStatus,
  type PipelineStage,
  type PipelineStageId,
} from '@/lib/pipeline';
import { currentScript, deriveWorkflow, type Workflow } from '@/lib/workflow';
import { newIdempotencyKey } from './client';
import { ApiError } from './errors';
import * as api from './endpoints';

/** How often a screen re-checks work that is running in the background. */
export const POLL_INTERVAL_MS = 3_000;

export const queryKeys = {
  limits: ['limits'] as const,
  projects: ['projects'] as const,
  projectList: ['projects', 'list'] as const,
  project: (id: string) => ['projects', id] as const,
  sources: (id: string) => ['projects', id, 'sources'] as const,
  chunks: (id: string, sourceId: string) =>
    ['projects', id, 'sources', sourceId, 'chunks'] as const,
  topics: (id: string) => ['projects', id, 'topics'] as const,
  coverage: (id: string) => ['projects', id, 'topics', 'coverage'] as const,
  jobs: (id: string) => ['projects', id, 'jobs'] as const,
  scripts: (id: string) => ['projects', id, 'scripts'] as const,
  script: (id: string, scriptId: string) => ['projects', id, 'scripts', scriptId] as const,
  scriptCoverage: (id: string, scriptId: string) =>
    ['projects', id, 'scripts', scriptId, 'coverage'] as const,
  synthesis: (id: string, scriptId: string) =>
    ['projects', id, 'scripts', scriptId, 'synthesis'] as const,
  storyboard: (id: string, scriptId: string) =>
    ['projects', id, 'scripts', scriptId, 'storyboard'] as const,
  render: (id: string, scriptId: string, orientation: string, quality: string) =>
    ['projects', id, 'scripts', scriptId, 'render', orientation, quality] as const,
  renderAll: (id: string, scriptId: string) =>
    ['projects', id, 'scripts', scriptId, 'render'] as const,
  renderProgress: (id: string) => ['projects', id, 'render-progress'] as const,
  claims: (id: string) => ['projects', id, 'claims'] as const,
};

// --- reads ------------------------------------------------------------------------------

export const PROJECT_PAGE_SIZE = 20;

export function useProjectList() {
  return useInfiniteQuery({
    queryKey: queryKeys.projectList,
    queryFn: ({ pageParam }) => api.listProjects({ cursor: pageParam, limit: PROJECT_PAGE_SIZE }),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.nextCursor,
  });
}

export function useProject(projectId: string) {
  return useQuery({
    queryKey: queryKeys.project(projectId),
    queryFn: () => api.getProject(projectId),
  });
}

export function useSources(projectId: string) {
  return useQuery({
    queryKey: queryKeys.sources(projectId),
    queryFn: () => api.listSources(projectId),
  });
}

export function useTopics(projectId: string) {
  return useQuery({
    queryKey: queryKeys.topics(projectId),
    queryFn: () => api.listTopics(projectId),
  });
}

/** Whether the document backs each keyword the person typed. Reads the claims, so it is
 * refreshed whenever topics or claims change (they share the `topics` key prefix). */
export function useKeywordCoverage(projectId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.coverage(projectId),
    queryFn: () => api.getKeywordCoverage(projectId),
    enabled,
  });
}

/** The project's recent jobs, polled for as long as one of them is queued or running. */
export function useJobs(projectId: string) {
  return useQuery({
    queryKey: queryKeys.jobs(projectId),
    queryFn: () => api.listJobs(projectId),
    refetchInterval: (query) => (query.state.data?.some(isActiveJob) ? POLL_INTERVAL_MS : false),
  });
}

/** The project's scripts, polled while the newest is still being written. */
export function useScripts(projectId: string) {
  return useQuery({
    queryKey: queryKeys.scripts(projectId),
    queryFn: () => api.listScripts(projectId),
    refetchInterval: (query) =>
      currentScript(query.state.data)?.status === 'pending' ? POLL_INTERVAL_MS : false,
  });
}

export function useScriptDetail(projectId: string, scriptId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.script(projectId, scriptId ?? ''),
    queryFn: () => api.getScript(projectId, scriptId as string),
    enabled: scriptId !== undefined,
  });
}

/** How often the topic-coverage report is re-read: it changes as narration, scenes and renders do. */
export const COVERAGE_REFRESH_MS = 20_000;

/** A script's topic-coverage report (computed fresh by the API on every read). */
export function useScriptCoverage(projectId: string, scriptId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.scriptCoverage(projectId, scriptId ?? ''),
    queryFn: () => api.getScriptCoverage(projectId, scriptId as string),
    enabled: scriptId !== undefined,
    refetchInterval: COVERAGE_REFRESH_MS,
  });
}

/** A script's synthesis status, polled while its most recent job is still queued or running. */
export function useSynthesisStatus(projectId: string, scriptId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.synthesis(projectId, scriptId ?? ''),
    queryFn: () => api.getSynthesisStatus(projectId, scriptId as string),
    enabled: scriptId !== undefined,
    refetchInterval: (query) => {
      const job = query.state.data?.job;
      return job && isActiveJob(job) ? POLL_INTERVAL_MS : false;
    },
  });
}

/** A script's storyboard status, polled while its most recent job is still queued or running. */
export function useStoryboardStatus(projectId: string, scriptId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.storyboard(projectId, scriptId ?? ''),
    queryFn: () => api.getStoryboardStatus(projectId, scriptId as string),
    enabled: scriptId !== undefined,
    refetchInterval: (query) => {
      const job = query.state.data?.job;
      return job && isActiveJob(job) ? POLL_INTERVAL_MS : false;
    },
  });
}

/** How often a running render's progress is re-read (a single cheap query). */
export const RENDER_POLL_INTERVAL_MS = 2_000;

/** How often a render status that is blocked is re-read, so a prerequisite finishing elsewhere shows. */
export const RENDER_BLOCKED_REFRESH_MS = 5_000;

/**
 * A script's render status for one orientation and quality: every scene's state, whether the
 * current video is up to date, and what stands in the way. Read fresh whenever the render job
 * changes state (the panel invalidates it); the progress query below polls a running render.
 * While something blocks the render (an incomplete storyboard, say) it is also re-read every few
 * seconds: the storyboard or narration job that clears the blocker runs outside this panel, and
 * a page left open must not keep showing "storyboard incomplete" once it is complete.
 */
export function useRenderStatus(
  projectId: string,
  scriptId: string | undefined,
  orientation: Orientation,
  quality: RenderQuality,
) {
  return useQuery({
    queryKey: queryKeys.render(projectId, scriptId ?? '', orientation, quality),
    queryFn: () => api.getRenderStatus(projectId, scriptId as string, orientation, quality),
    enabled: scriptId !== undefined,
    refetchInterval: (query) =>
      query.state.data && query.state.data.blockers.length > 0 ? RENDER_BLOCKED_REFRESH_MS : false,
  });
}

/** The latest render job and its live progress, polled for as long as the job is queued or running. */
export function useRenderProgress(projectId: string, enabled = true) {
  return useQuery({
    queryKey: queryKeys.renderProgress(projectId),
    queryFn: () => api.getRenderProgress(projectId),
    enabled,
    refetchInterval: (query) => {
      const job = query.state.data?.job;
      return job && isActiveJob(job) ? RENDER_POLL_INTERVAL_MS : false;
    },
  });
}

/** Every claim verification the project has, manual and extracted alike. */
export function useClaimVerifications(projectId: string) {
  return useQuery({
    queryKey: queryKeys.claims(projectId),
    queryFn: () => api.listClaimVerifications(projectId),
  });
}

/** Whether the project has any claim verified as supported - what a script may be written from. */
export function useSupportedClaimCount(projectId: string) {
  return useQuery({
    queryKey: queryKeys.claims(projectId),
    queryFn: () => api.listClaimVerifications(projectId),
    // A topic-only lesson has no document, so its statements are general knowledge: they are
    // what a script may be written from there, and are labelled as unchecked wherever shown.
    select: (claims) =>
      claims.filter((claim) => claim.status === 'supported' || claim.status === 'general_knowledge')
        .length,
  });
}

/** The text of a source's chunks, for showing the passage a topic was drawn from. */
export function useSourceChunks(projectId: string, sourceId: string | undefined) {
  return useQuery({
    queryKey: queryKeys.chunks(projectId, sourceId ?? ''),
    queryFn: () => api.listSourceChunks(projectId, sourceId as string),
    enabled: sourceId !== undefined,
    staleTime: 10 * 60_000,
  });
}

// --- the workspace ----------------------------------------------------------------------

export interface Workspace {
  project: Project | undefined;
  workflow: Workflow | undefined;
  sources: ReturnType<typeof useSources>;
  topics: ReturnType<typeof useTopics>;
  jobs: ReturnType<typeof useJobs>;
  scripts: ReturnType<typeof useScripts>;
  claims: ReturnType<typeof useClaimVerifications>;
  /** The project itself could not be loaded. */
  error: unknown;
  isLoading: boolean;
}

/**
 * Everything one project's screens need, and the workflow derived from it. The queries are
 * shared through the cache, so calling this from a layout and from a page costs nothing extra.
 */
export function useWorkspace(projectId: string): Workspace {
  const projectQuery = useProject(projectId);
  const sources = useSources(projectId);
  const topics = useTopics(projectId);
  const jobs = useJobs(projectId);
  const scripts = useScripts(projectId);
  const claims = useClaimVerifications(projectId);
  const queryClient = useQueryClient();

  // When a background job finishes, what it produced is now stored: fetch it straight away
  // instead of waiting for the next scheduled refresh.
  const jobSignature = (jobs.data ?? []).map((job) => `${job.id}:${job.status}`).join('|');
  const settled = useRef<string | null>(null);
  useEffect(() => {
    if (jobs.data === undefined) return;
    if (settled.current !== null && settled.current !== jobSignature) {
      void queryClient.invalidateQueries({ queryKey: queryKeys.topics(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.scripts(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.sources(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.claims(projectId) });
    }
    settled.current = jobSignature;
  }, [jobSignature, jobs.data, projectId, queryClient]);

  const project = projectQuery.data;
  const workflow = project
    ? deriveWorkflow({
        project,
        sources: sources.data,
        topics: topics.data,
        jobs: jobs.data,
        scripts: scripts.data,
      })
    : undefined;

  return {
    project,
    workflow,
    sources,
    topics,
    jobs,
    scripts,
    claims,
    error: projectQuery.error,
    isLoading: projectQuery.isPending,
  };
}

/**
 * The eight pipeline stages of one project, each read from the API. It reuses the queries the
 * narration, storyboard and video panels already make (same keys, so one request serves both) and
 * asks for a later stage only once the one before it is complete - never a call the stage's own page
 * would refuse. Loaded project and workflow required.
 */
export function usePipeline(workspace: {
  project: Project;
  workflow: Workflow;
  sources: ReturnType<typeof useSources>;
  topics: ReturnType<typeof useTopics>;
  jobs: ReturnType<typeof useJobs>;
  scripts: ReturnType<typeof useScripts>;
  claims: ReturnType<typeof useClaimVerifications>;
}): PipelineStage[] {
  const { project, workflow, sources, topics, jobs, scripts, claims } = workspace;
  const queryClient = useQueryClient();
  const script = workflow.script;
  // An approved script over the word limit feeds nothing: no later stage is read for it.
  const approved = script?.status === 'approved' && !exceedsWordLimit(script, project);

  const synthesis = useSynthesisStatus(project.id, approved ? script.id : undefined);
  const measuredDurationMs =
    synthesis.data?.script.measured_duration_ms ?? script?.measured_duration_ms;
  const narrated = approved && measuredDurationMs !== null && measuredDurationMs !== undefined;

  const storyboard = useStoryboardStatus(project.id, narrated ? script.id : undefined);
  const storyboardComplete = narrated && storyboard.data?.is_complete === true;

  const renderScriptId = storyboardComplete ? script.id : undefined;
  const finalRender = useRenderStatus(project.id, renderScriptId, project.orientation, 'high');
  const previewRender = useRenderStatus(project.id, renderScriptId, project.orientation, 'low');
  const renderProgress = useRenderProgress(project.id, storyboardComplete);

  // A stage's own polling stops when its job ends, but a finished job can change what the stages
  // after it should say (a re-narration makes scenes stale, a new storyboard makes a video out of
  // date): read them again whenever a job settles, as the panels themselves do.
  const renderJob = renderProgress.data?.job ?? null;
  const signature = [
    renderJob ? `${renderJob.id}:${renderJob.status}` : '',
    synthesis.data?.job ? `${synthesis.data.job.id}:${synthesis.data.job.status}` : '',
    storyboard.data?.job ? `${storyboard.data.job.id}:${storyboard.data.job.status}` : '',
    String(storyboard.data?.is_complete),
    String(measuredDurationMs),
  ].join('|');
  const previous = useRef<string | null>(null);
  useEffect(() => {
    if (previous.current !== null && previous.current !== signature && script) {
      void queryClient.invalidateQueries({ queryKey: queryKeys.storyboard(project.id, script.id) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.renderAll(project.id, script.id) });
    }
    previous.current = signature;
  }, [signature, queryClient, project.id, script]);

  // The moment a render job ends, what it made is stored but the status read before it still says
  // "not rendered": until the fresh read arrives say nothing rather than something out of date.
  const renderStatus = pickRenderStatus([finalRender.data, previewRender.data]);
  const refreshingRender = finalRender.isFetching || previewRender.isFetching;
  const settledRender =
    renderJob?.status === 'succeeded' && refreshingRender && !renderStatus?.is_complete
      ? undefined
      : renderStatus;

  const failed = new Set<PipelineStageId>();
  if (synthesis.isError) failed.add('narration');
  if (storyboard.isError) failed.add('storyboard');
  if ((finalRender.isError && previewRender.isError) || renderProgress.isError) failed.add('video');
  if (sources.isError) failed.add('source');
  if (topics.isError || jobs.isError) failed.add('topics');
  if (claims.isError || jobs.isError) failed.add('claims');
  if (scripts.isError) failed.add('script');

  return derivePipeline({
    project,
    workflow,
    sources: sources.data,
    topics: topics.data,
    jobs: jobs.data,
    scripts: scripts.data,
    claims: claims.data,
    synthesis: synthesis.data,
    storyboard: storyboard.data,
    render: settledRender,
    renderJob: renderProgress.data ? renderJob : undefined,
    renderProgress: renderProgress.data?.progress,
    failed,
  });
}

/**
 * Just enough to label a project in a list: its scripts and jobs. Two small requests, only for
 * the rows being shown, and cached so opening the project afterwards is instant.
 */
export function useProjectStage(project: Project): Workflow {
  const jobs = useJobs(project.id);
  const scripts = useScripts(project.id);
  return deriveWorkflow({ project, jobs: jobs.data, scripts: scripts.data });
}

// --- writes -----------------------------------------------------------------------------

/**
 * A mutation that sends an `Idempotency-Key`, and keeps sending the *same* one when the person
 * retries the *same* request after an outcome that is unknown (a timeout, a dropped connection,
 * a server fault) - so a replay is deduplicated by the API instead of doing the work twice.
 * A different request, a definite rejection, or a success all start with a fresh key.
 */
export function useIdempotentMutation<TVariables, TData>(
  mutationFn: (variables: TVariables, key: string) => Promise<TData>,
  options: Omit<UseMutationOptions<TData, Error, TVariables>, 'mutationFn'> = {},
) {
  const attempt = useRef<{ signature: string; key: string } | null>(null);

  return useMutation<TData, Error, TVariables>({
    ...options,
    mutationFn: async (variables) => {
      const signature = signatureOf(variables);
      if (attempt.current?.signature !== signature) {
        attempt.current = { signature, key: newIdempotencyKey() };
      }
      const { key } = attempt.current;
      try {
        const data = await mutationFn(variables, key);
        attempt.current = null;
        return data;
      } catch (error) {
        if (!(error instanceof ApiError && error.outcomeUnknown)) attempt.current = null;
        throw error;
      }
    },
  });
}

/** Identifies "the same request". `String(...)` because `JSON.stringify(undefined)` is not a string. */
export function signatureOf(variables: unknown): string {
  return String(
    JSON.stringify(variables, (_key, value) =>
      typeof File !== 'undefined' && value instanceof File
        ? `file:${value.name}:${value.size}:${value.lastModified}`
        : value,
    ),
  );
}

export function useCreateProject() {
  const queryClient = useQueryClient();
  return useIdempotentMutation((body: ProjectCreateRequest, key) => api.createProject(body, key), {
    onSuccess: (project) => {
      queryClient.setQueryData(queryKeys.project(project.id), project);
      void queryClient.invalidateQueries({ queryKey: queryKeys.projectList });
    },
  });
}

export function useUpdateProject(projectId: string) {
  const queryClient = useQueryClient();
  return useIdempotentMutation(
    (body: ProjectUpdateRequest, key) => api.updateProject(projectId, body, key),
    {
      onSuccess: (project) => {
        queryClient.setQueryData(queryKeys.project(projectId), project);
        void queryClient.invalidateQueries({ queryKey: queryKeys.projectList });
      },
    },
  );
}

export function useDeleteProject(projectId: string) {
  const queryClient = useQueryClient();
  return useIdempotentMutation((_: void, key) => api.deleteProject(projectId, key), {
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: queryKeys.project(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.projectList });
    },
  });
}

export function useUploadSource(projectId: string) {
  const queryClient = useQueryClient();
  return useIdempotentMutation((file: File, key) => api.uploadSource(projectId, file, key), {
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.sources(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.jobs(projectId) });
    },
  });
}

export function usePasteText(projectId: string) {
  const queryClient = useQueryClient();
  return useIdempotentMutation(
    (input: { title: string; text: string }, key) => api.pasteTextSource(projectId, input, key),
    {
      onSuccess: () => {
        void queryClient.invalidateQueries({ queryKey: queryKeys.sources(projectId) });
        void queryClient.invalidateQueries({ queryKey: queryKeys.jobs(projectId) });
      },
    },
  );
}

export function useAddKeywords(projectId: string) {
  const queryClient = useQueryClient();
  return useIdempotentMutation(
    (keywords: string[], key) => api.addKeywords(projectId, keywords, key),
    {
      onSuccess: () => {
        void queryClient.invalidateQueries({ queryKey: queryKeys.topics(projectId) });
      },
    },
  );
}

export function useStartExtraction(projectId: string) {
  const queryClient = useQueryClient();
  return useIdempotentMutation(
    (options: { replace: boolean }, key) => api.startTopicExtraction(projectId, options, key),
    {
      onSuccess: (job: Job) => {
        // Show the new job at once, so the screen switches to "in progress" without a gap.
        queryClient.setQueryData<Job[]>(queryKeys.jobs(projectId), (jobs) => [
          job,
          ...(jobs ?? []).filter((existing) => existing.id !== job.id),
        ]);
        void queryClient.invalidateQueries({ queryKey: queryKeys.jobs(projectId) });
      },
    },
  );
}

/**
 * Turn the project's accepted topics into candidate claims and verify each one (Phase 6).
 * Additive: calling it again after accepting more topics covers only the new ones, so this
 * always sends `replace: false` - the ordinary, idempotent way to extend coverage.
 */
export function useStartClaimExtraction(projectId: string) {
  const queryClient = useQueryClient();
  return useIdempotentMutation(
    (_: void, key) => api.startClaimExtraction(projectId, { replace: false }, key),
    {
      onSuccess: (job: Job) => {
        // Show the new job at once, so the screen switches to "in progress" without a gap.
        queryClient.setQueryData<Job[]>(queryKeys.jobs(projectId), (jobs) => [
          job,
          ...(jobs ?? []).filter((existing) => existing.id !== job.id),
        ]);
        void queryClient.invalidateQueries({ queryKey: queryKeys.jobs(projectId) });
      },
    },
  );
}

interface TopicEdit {
  topicId: string;
  patch: TopicUpdateRequest;
}

export function useUpdateTopic(projectId: string) {
  const queryClient = useQueryClient();
  const key = queryKeys.topics(projectId);
  return useIdempotentMutation(
    ({ topicId, patch }: TopicEdit, idempotencyKey) =>
      api.updateTopic(projectId, topicId, patch, idempotencyKey),
    {
      // Accepting or rejecting should feel instant; roll back if the API says no.
      onMutate: async ({ topicId, patch }) => {
        await queryClient.cancelQueries({ queryKey: key });
        const previous = queryClient.getQueryData<Topic[]>(key);
        queryClient.setQueryData<Topic[]>(key, (topics) =>
          topics?.map((topic) => (topic.id === topicId ? applyTopicPatch(topic, patch) : topic)),
        );
        return { previous };
      },
      // The saved topic is the truth: show what the API stored, not what was asked for.
      onSuccess: (saved: Topic) => {
        queryClient.setQueryData<Topic[]>(key, (topics) =>
          topics?.map((topic) => (topic.id === saved.id ? saved : topic)),
        );
      },
      onError: (_error, _variables, context) => {
        const previous = (context as { previous?: Topic[] } | undefined)?.previous;
        if (previous) queryClient.setQueryData(key, previous);
      },
      onSettled: () => {
        void queryClient.invalidateQueries({ queryKey: key });
      },
    },
  );
}

/**
 * Give many topics the same decision in one request ("accept all that need review"). Waits for
 * the API - nothing is shown as decided until it is stored - then redraws from the saved topics
 * and re-reads the list.
 */
export function useDecideTopics(projectId: string) {
  const queryClient = useQueryClient();
  const key = queryKeys.topics(projectId);
  return useIdempotentMutation(
    (input: TopicDecisionsRequest, idempotencyKey) =>
      api.decideTopics(projectId, input, idempotencyKey),
    {
      onSuccess: (saved: Topic[]) => {
        const byId = new Map(saved.map((topic) => [topic.id, topic]));
        queryClient.setQueryData<Topic[]>(key, (topics) =>
          topics?.map((topic) => byId.get(topic.id) ?? topic),
        );
      },
      onSettled: () => {
        void queryClient.invalidateQueries({ queryKey: key });
      },
    },
  );
}

function applyTopicPatch(topic: Topic, patch: TopicUpdateRequest): Topic {
  return {
    ...topic,
    ...(patch.status != null ? { status: patch.status } : {}),
    ...(patch.title != null ? { title: patch.title } : {}),
    ...(patch.summary !== undefined ? { summary: patch.summary } : {}),
  };
}

export function useGenerateScript(projectId: string) {
  const queryClient = useQueryClient();
  return useIdempotentMutation((_: void, key) => api.generateScript(projectId, key), {
    onSuccess: (script: Script) => {
      // The API supersedes whatever script was live when it queues a new one; mirror that now.
      queryClient.setQueryData<Script[]>(queryKeys.scripts(projectId), (scripts) => [
        script,
        ...(scripts ?? [])
          .filter((existing) => existing.id !== script.id)
          .map((existing) => ({ ...existing, status: 'superseded' as const })),
      ]);
      void queryClient.invalidateQueries({ queryKey: queryKeys.scripts(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.jobs(projectId) });
    },
  });
}

export function useApproveScript(projectId: string) {
  const queryClient = useQueryClient();
  return useIdempotentMutation(
    (scriptId: string, key) => api.approveScript(projectId, scriptId, key),
    {
      onSuccess: () => {
        void queryClient.invalidateQueries({ queryKey: queryKeys.scripts(projectId) });
      },
    },
  );
}

export function useEnqueueSynthesis(projectId: string, scriptId: string) {
  const queryClient = useQueryClient();
  return useIdempotentMutation((_: void, key) => api.enqueueSynthesis(projectId, scriptId, key), {
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.synthesis(projectId, scriptId) });
    },
  });
}

export function useEnqueueStoryboard(projectId: string, scriptId: string) {
  const queryClient = useQueryClient();
  return useIdempotentMutation((_: void, key) => api.enqueueStoryboard(projectId, scriptId, key), {
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.storyboard(projectId, scriptId) });
    },
  });
}

export function useEnqueueRender(projectId: string, scriptId: string) {
  const queryClient = useQueryClient();
  return useIdempotentMutation(
    (body: { orientation: Orientation; quality: RenderQuality }, key) =>
      api.enqueueRender(projectId, scriptId, body, key),
    {
      onSuccess: () => {
        void queryClient.invalidateQueries({ queryKey: queryKeys.renderProgress(projectId) });
        void queryClient.invalidateQueries({ queryKey: queryKeys.jobs(projectId) });
        void queryClient.invalidateQueries({ queryKey: queryKeys.renderAll(projectId, scriptId) });
      },
    },
  );
}

export function useRetryRender(projectId: string, scriptId: string) {
  const queryClient = useQueryClient();
  return useIdempotentMutation((_: void, key) => api.retryRender(projectId, key), {
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: queryKeys.renderProgress(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.jobs(projectId) });
      void queryClient.invalidateQueries({ queryKey: queryKeys.renderAll(projectId, scriptId) });
    },
  });
}

/**
 * The range of target durations the API supports (`GET /v1/limits`): the one source the length
 * control, the wizard and the checks use, so the web app keeps no copy of the number. Until the
 * answer arrives - or if it cannot be read - the shipped policy stands in
 * (`FALLBACK_DURATION_RANGE`); the API enforces its own limit either way.
 */
export function useDurationRange(): DurationRange {
  const limits = useQuery({
    queryKey: queryKeys.limits,
    queryFn: api.getLimits,
    staleTime: 5 * 60_000,
    retry: 1,
  });
  return useMemo(() => durationRangeFrom(limits.data), [limits.data]);
}
