/**
 * API contracts for EduToon AI.
 *
 * Everything here is derived from `openapi.json`, which `apps/api/scripts/export_openapi.py`
 * writes from the FastAPI application. Regenerate with `make contracts`; never edit
 * `src/schema.d.ts` by hand and never re-declare an API shape elsewhere - alias it from here.
 */
import type { components } from './src/schema';

export type { components, operations, paths } from './src/schema';

type Schemas = components['schemas'];

export type Project = Schemas['ProjectResponse'];
export type ProjectCreateRequest = Schemas['ProjectCreateRequest'];
export type ProjectUpdateRequest = Schemas['ProjectUpdateRequest'];
export type ProjectList = Schemas['ProjectListResponse'];

export type Source = Schemas['UploadedSourceResponse'];
export type SourceChunk = Schemas['SourceChunkResponse'];

export type Topic = Schemas['TopicResponse'];
export type TopicEvidence = Schemas['TopicEvidenceResponse'];
export type TopicUpdateRequest = Schemas['TopicUpdateRequest'];
export type TopicDecisionsRequest = Schemas['TopicDecisionsRequest'];

export type Job = Schemas['JobResponse'];

export type Script = Schemas['ScriptResponse'];
export type ScriptDetail = Schemas['ScriptDetailResponse'];
export type ScriptCoverage = Schemas['ScriptCoverageResponse'];
export type TopicCoverage = Schemas['TopicCoverageResponse'];
export type ScriptSegment = Schemas['ScriptSegmentResponse'];
export type CitedClaim = Schemas['CitedClaimResponse'];

export type SynthesisStatus = Schemas['SynthesisStatusResponse'];
export type SynthesisSegment = Schemas['SynthesisSegmentResponse'];
export type SegmentAudio = Schemas['SegmentAudioResponse'];

export type StoryboardEnqueueResponse = Schemas['StoryboardEnqueueResponse'];
export type StoryboardStatus = Schemas['StoryboardStatusResponse'];
export type SegmentStoryboard = Schemas['SegmentStoryboardResponse'];
export type Scene = Schemas['SceneResponse'];

export type RenderEnqueueRequest = Schemas['RenderEnqueueRequest'];
export type RenderEnqueueResponse = Schemas['RenderEnqueueResponse'];
export type RenderEstimate = Schemas['RenderEstimateResponse'];
export type RenderStatus = Schemas['RenderStatusResponse'];
export type RenderScene = Schemas['RenderSceneResponse'];
export type RenderOutput = Schemas['RenderOutputResponse'];
export type RenderProgress = Schemas['RenderProgressResponse'];
export type RenderProgressStatus = Schemas['RenderProgressStatusResponse'];

export type ClaimVerification = Schemas['ClaimVerificationResponse'];

export type Me = Schemas['MeResponse'];
export type Limits = Schemas['LimitsResponse'];
export type UserSummary = Schemas['UserResponse'];
export type UserUpdateRequest = Schemas['UserUpdateRequest'];
export type Invitation = Schemas['InvitationResponse'];
export type InvitationCreated = Schemas['InvitationCreatedResponse'];
export type Role = Me['role'];

export type Course = Schemas['CourseResponse'];
export type Module = Schemas['ModuleResponse'];
export type ModulePublishRequest = Schemas['ModulePublishRequest'];
export type Enrolment = Schemas['EnrolmentResponse'];
export type MyCourse = Schemas['MyCourseResponse'];
export type MyModule = Schemas['MyModuleResponse'];
export type EmployeeAssessment = Schemas['EmployeeAssessmentResponse'];
export type EmployeeQuestion = Schemas['EmployeeQuestionResponse'];
export type AdminAssessment = Schemas['AdminAssessmentResponse'];
export type AssessmentPutRequest = Schemas['AssessmentPutRequest'];
export type Attempt = Schemas['AttemptResponse'];
export type AttemptSubmitRequest = Schemas['AttemptSubmitRequest'];

export type InstructionNote = Schemas['InstructionNoteResponse'];
export type KeywordCoverage = Schemas['KeywordCoverageResponse'];
export type KeywordCoverageItem = Schemas['KeywordCoverageItemResponse'];

/** The vocabularies below are the API's own `Literal` types, read back out of the schema. */
export type Orientation = Project['orientation'];
export type Language = Project['language'];
export type ProjectSourceType = Project['source_type'];
export type TopicStatus = Topic['status'];
export type TopicOrigin = Topic['origin'];
export type ScriptStatus = Script['status'];
export type JobKind = Job['kind'];
export type JobStatus = Job['status'];
export type SourceStatus = Source['status'];
export type VerdictStatus = CitedClaim['status'];
export type AudioStatus = SegmentAudio['status'];
export type SceneTemplate = Scene['template'];
export type RenderQuality = RenderEnqueueRequest['quality'];
export type RenderSceneState = RenderScene['state'];
