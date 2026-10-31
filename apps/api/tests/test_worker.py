"""``worker`` - the background job poll/claim/dispatch loop (Phase C/D).

``process_one_job`` needs to open more than one session per call (a short
claim transaction, then a separate one for the handler), so these tests
give it a real ``async_sessionmaker`` rather than the single ``db_session``
instance most other tests use directly. ``worker_sessionmaker`` below binds
that sessionmaker to ``db_session``'s own connection, in the same
``create_savepoint`` mode the ``db_session`` fixture itself uses - every
session `process_one_job` opens shares the one outer transaction that the
``db_session`` fixture rolls back at the end, so nothing written by these
tests persists past them, exactly like every other test in this suite.

The real cross-connection concurrency test at the bottom
(``test_claim_next_is_never_won_by_two_concurrent_claimants``) is the one
exception: it needs two genuinely independent connections to exercise
``FOR UPDATE SKIP LOCKED`` for real, so it follows ``test_session_commit.py``'s
pattern instead - the real engine, real commits, manual cleanup.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from anthropic import AsyncAnthropic
from anthropic.types import Message, ToolUseBlock
from anthropic.types import Usage as AnthropicUsage
from openai import AsyncOpenAI
from openai.types import CreateEmbeddingResponse, Embedding
from openai.types.create_embedding_response import Usage
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import edutoon.db.session as session_module
from edutoon.core.config import get_settings
from edutoon.db.database import dispose_engine, get_engine
from edutoon.db.session import get_sessionmaker
from edutoon.db.tables import jobs as jobs_table
from edutoon.db.tables import projects as projects_table
from edutoon.db.tables import users as users_table
from edutoon.providers import errors as provider_errors
from edutoon.providers.embeddings import Embeddings
from edutoon.providers.llm import LLM
from edutoon.providers.storage import Storage, get_storage_client
from edutoon.repositories import claim_verifications as claim_verifications_repo
from edutoon.repositories import jobs as jobs_repo
from edutoon.repositories import project_topics as project_topics_repo
from edutoon.repositories import projects as projects_repo
from edutoon.repositories import script_segment_audio as script_segment_audio_repo
from edutoon.repositories import script_segment_scenes as script_segment_scenes_repo
from edutoon.repositories import scripts as scripts_repo
from edutoon.repositories import source_chunks as source_chunks_repo
from edutoon.repositories import uploaded_sources as uploaded_sources_repo
from edutoon.repositories import users as users_repo
from edutoon.repositories.claim_verifications import NewClaimCitation
from edutoon.repositories.scripts import NewScriptSegment
from edutoon.repositories.source_chunks import NewSourceChunk
from edutoon.services import claim_extraction as claim_extraction_service
from edutoon.services import evidence as evidence_service
from edutoon.services import job_errors
from edutoon.services import script_audio as script_audio_service
from edutoon.services import scripts as scripts_service
from edutoon.services import storyboard as storyboard_service
from edutoon.services import topic_extraction as topic_extraction_service
from edutoon.worker.dispatch import JOB_HANDLERS, WorkerProviders
from edutoon.worker.runner import process_one_job
from tests.leaky_errors import assert_clean, leaky_anthropic, leaky_db_error
from tests.storage_isolation import SEGMENTS_BUCKET, UPLOADS_BUCKET
from tests.usage_helpers import usage_of

# Stands in for an external provider (OpenAI / Anthropic): these tests prove how our code
# handles a response, never how a real provider behaves. See "Provider-mocked tests"
# in apps/api/README.md.
pytestmark = pytest.mark.provider_mocked

EMBEDDING_MODEL = "text-embedding-3-small"
LLM_MODEL = "claude-sonnet-5"


@pytest.fixture
async def worker_sessionmaker(db_session: AsyncSession) -> async_sessionmaker[AsyncSession]:
    connection = await db_session.connection()
    return async_sessionmaker(
        bind=connection, join_transaction_mode="create_savepoint", expire_on_commit=False
    )


def _fake_embeddings(
    monkeypatch: Any, vector_for: dict[str, list[float]] | None = None
) -> Embeddings:
    client = AsyncOpenAI(api_key="sk-test-not-a-real-key")

    async def _create(*, input, model, **_kwargs):  # noqa: ANN001, ARG001 - test double
        vectors = [(vector_for or {}).get(text, [0.0] * 1536) for text in input]
        return CreateEmbeddingResponse(
            object="list",
            model=model,
            usage=Usage(prompt_tokens=0, total_tokens=0),
            data=[
                Embedding(object="embedding", index=i, embedding=v) for i, v in enumerate(vectors)
            ],
        )

    monkeypatch.setattr(client.embeddings, "create", _create)
    return Embeddings(client, model=EMBEDDING_MODEL)


def _idle_llm() -> LLM:
    """An LLM client never expected to be called - for tests that only
    exercise the ``build_evidence`` handler but still need to fill
    ``WorkerProviders.llm``.
    """
    return LLM(AsyncAnthropic(api_key="sk-ant-test-not-a-real-key"), model=LLM_MODEL)


def _idle_embeddings() -> Embeddings:
    return Embeddings(AsyncOpenAI(api_key="sk-test-not-a-real-key"), model=EMBEDDING_MODEL)


def _idle_storage() -> Storage:
    """A storage client never expected to be called - for tests that don't
    exercise the ``synthesise_voice`` handler but still need to fill
    ``WorkerProviders.storage``.
    """
    return Storage(client=None)


_IDLE_VOICES_DIR = Path("var/piper-voices")


def _idle_providers() -> WorkerProviders:
    """Providers none of which is expected to be called."""
    return WorkerProviders(
        embeddings=_idle_embeddings(),
        llm=_idle_llm(),
        script_llm=_idle_llm(),
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )


# A project created with no explicit generation settings gets
# ``DEFAULT_TARGET_DURATION_MS`` (5 minutes); at ``SCRIPT_WORDS_PER_MINUTE``'s
# default (150), 750 words lands dead centre of that target, so a single
# section call's narration does not itself trip Phase 7's duration-correction
# pass and turn "one call" tests into "two calls" by accident.
_ON_TARGET_WORD_COUNT = 750


def _fake_script_llm(
    monkeypatch: Any,
    *,
    topic_id: Any,
    claim_id: Any,
    title: str = "A title",
    narration_words: int = _ON_TARGET_WORD_COUNT,
    model: str = LLM_MODEL,
) -> LLM:
    """An LLM double answering both Phase 7 script-generation calls: the
    outline call (for whatever topics it is given) and the section call for
    ``topic_id``, citing ``claim_id``. The narration is padded to
    ``narration_words`` words (see ``_ON_TARGET_WORD_COUNT``) so a test that
    is not itself about duration correction does not trigger it by accident.
    """
    client = AsyncAnthropic(api_key="sk-ant-test-not-a-real-key")
    narration = " ".join(["fact"] * narration_words)  # shares wording with the claim it cites

    async def _create(*, tool_choice: dict[str, str], **_kwargs: Any) -> Message:
        name = tool_choice["name"]
        if name == "submit_outline":
            tool_input: dict[str, Any] = {
                "title": title,
                "topics": [{"topic_id": str(topic_id), "purpose": "p", "key_concepts": []}],
            }
        elif name == "submit_section":
            tool_input = {"segments": [{"narration_text": narration, "claim_ids": [str(claim_id)]}]}
        else:  # pragma: no cover - a test bug, not a production path
            raise AssertionError(f"unexpected tool_choice: {tool_choice}")
        return Message(
            id="msg_1",
            content=[ToolUseBlock(type="tool_use", id="toolu_1", name=name, input=tool_input)],
            model=model,
            role="assistant",
            type="message",
            usage=AnthropicUsage(input_tokens=10, output_tokens=20),
        )

    monkeypatch.setattr(client.messages, "create", AsyncMock(side_effect=_create))
    return LLM(client, model=model)


def _fake_topics_llm(
    monkeypatch: Any, topics: list[dict[str, Any]], *, model: str = LLM_MODEL
) -> LLM:
    client = AsyncAnthropic(api_key="sk-ant-test-not-a-real-key")
    message = Message(
        id="msg_1",
        content=[
            ToolUseBlock(
                type="tool_use", id="toolu_1", name="submit_topics", input={"topics": topics}
            )
        ],
        model=model,
        role="assistant",
        type="message",
        usage=AnthropicUsage(input_tokens=11, output_tokens=22),
    )
    monkeypatch.setattr(client.messages, "create", AsyncMock(return_value=message))
    return LLM(client, model=model)


def _fake_claims_llm(
    monkeypatch: Any, claims: list[dict[str, Any]], *, model: str = LLM_MODEL
) -> LLM:
    client = AsyncAnthropic(api_key="sk-ant-test-not-a-real-key")
    message = Message(
        id="msg_1",
        content=[
            ToolUseBlock(
                type="tool_use", id="toolu_1", name="submit_claims", input={"claims": claims}
            )
        ],
        model=model,
        role="assistant",
        type="message",
        usage=AnthropicUsage(input_tokens=5, output_tokens=7),
    )
    monkeypatch.setattr(client.messages, "create", AsyncMock(return_value=message))
    return LLM(client, model=model)


def _create_of(llm: LLM) -> AsyncMock:
    """The patched ``messages.create`` double of an LLM built by ``_fake_llm`` /
    ``_fake_topics_llm`` - the one place these tests look inside an ``LLM``.
    """
    return llm._client.messages.create  # type: ignore[no-any-return]


async def _make_project(db_session: AsyncSession):
    owner = await users_repo.create(db_session, email=f"{uuid4()}@example.com")
    return await projects_repo.create(db_session, owner_id=owner.id, title="P", source_type="pdf")


async def _make_source_with_chunks(db_session: AsyncSession, project, num_chunks: int = 2):
    source = await uploaded_sources_repo.create(
        db_session,
        project_id=project.id,
        original_filename="notes.pdf",
        storage_bucket=UPLOADS_BUCKET,
        storage_key=f"{project.id}/{uuid4()}.pdf",
        byte_size=1024,
        checksum_sha256=uuid4().hex + uuid4().hex[:32],
    )
    await source_chunks_repo.create_many(
        db_session,
        [
            NewSourceChunk(
                source_id=source.id, project_id=project.id, chunk_index=i, content=f"chunk {i}"
            )
            for i in range(num_chunks)
        ],
    )
    return source


async def _project_with_supported_claim(db_session: AsyncSession):
    """A project with one *accepted* topic and one *supported* claim
    extracted for it - the minimum Phase 7's enqueue-time evidence gate
    requires.
    """
    project = await _make_project(db_session)
    topic = await project_topics_repo.create(
        db_session, project_id=project.id, title="A topic", status="accepted", origin="source"
    )
    source = await uploaded_sources_repo.create(
        db_session,
        project_id=project.id,
        original_filename="notes.pdf",
        storage_bucket=UPLOADS_BUCKET,
        storage_key=f"{project.id}/{uuid4()}.pdf",
        byte_size=1024,
        checksum_sha256=uuid4().hex + uuid4().hex[:32],
    )
    [chunk] = await source_chunks_repo.create_many(
        db_session,
        [
            NewSourceChunk(
                source_id=source.id, project_id=project.id, chunk_index=0, content="A fact."
            )
        ],
    )
    claim = await claim_verifications_repo.create(
        db_session,
        project_id=project.id,
        claim_text="A fact.",
        status="supported",
        embedding_model=EMBEDDING_MODEL,
        llm_model=LLM_MODEL,
        topic_id=topic.id,
        citations=[NewClaimCitation(source_chunk_id=chunk.id, similarity=0.9)],
    )
    return project, topic, claim


# --- process_one_job: empty queue -------------------------------------------------


async def test_process_one_job_returns_false_when_queue_is_empty(worker_sessionmaker):
    providers = _idle_providers()

    claimed_something = await process_one_job(worker_sessionmaker, providers)

    assert claimed_something is False


# --- process_one_job: build_evidence -----------------------------------------------


async def test_process_one_job_runs_the_build_evidence_handler(
    db_session, worker_sessionmaker, monkeypatch
):
    project = await _make_project(db_session)
    source = await _make_source_with_chunks(db_session, project, num_chunks=2)
    job = await evidence_service.enqueue_indexing_job(
        db_session, project_id=project.id, source_id=source.id
    )
    await db_session.commit()  # release the savepoint so the worker's own session sees it

    providers = WorkerProviders(
        embeddings=_fake_embeddings(monkeypatch),
        llm=_idle_llm(),
        script_llm=_idle_llm(),
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )
    claimed_something = await process_one_job(worker_sessionmaker, providers)

    assert claimed_something is True
    finished = await jobs_repo.get_by_id(db_session, job.id)
    assert finished is not None
    assert finished.status == "succeeded"
    assert finished.result == {"chunks_embedded": 2}
    assert finished.attempts == 1

    remaining = await source_chunks_repo.list_missing_embedding_by_source(db_session, source.id)
    assert remaining == []


async def test_process_one_job_marks_build_evidence_failed_on_a_provider_error(
    db_session, worker_sessionmaker
):
    project = await _make_project(db_session)
    source = await _make_source_with_chunks(db_session, project, num_chunks=1)
    job = await evidence_service.enqueue_indexing_job(
        db_session, project_id=project.id, source_id=source.id
    )
    await db_session.commit()

    client = AsyncOpenAI(api_key="sk-test-not-a-real-key")

    async def _boom(**_kwargs):
        raise RuntimeError("openai is unreachable")

    client.embeddings.create = _boom  # type: ignore[method-assign]
    providers = WorkerProviders(
        embeddings=Embeddings(client, model=EMBEDDING_MODEL),
        llm=_idle_llm(),
        script_llm=_idle_llm(),
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )

    claimed_something = await process_one_job(worker_sessionmaker, providers)

    assert claimed_something is True
    finished = await jobs_repo.get_by_id(db_session, job.id)
    assert finished is not None
    assert finished.status == "failed"
    assert finished.error == job_errors.GENERIC_ERROR
    assert "unreachable" not in finished.error


# --- process_one_job: generate_script -----------------------------------------------


async def test_process_one_job_runs_the_generate_script_handler(
    db_session, worker_sessionmaker, monkeypatch
):
    project, topic, claim = await _project_with_supported_claim(db_session)
    enqueued = await scripts_service.enqueue_script_generation(
        db_session, project_id=project.id, owner_id=project.owner_id, idempotency_key="k"
    )
    await db_session.commit()

    llm = _fake_script_llm(monkeypatch, topic_id=topic.id, claim_id=claim.id)
    providers = WorkerProviders(
        embeddings=_idle_embeddings(),
        llm=_idle_llm(),
        script_llm=llm,
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )

    claimed_something = await process_one_job(worker_sessionmaker, providers)

    assert claimed_something is True
    finished = await jobs_repo.get_by_id(db_session, enqueued.job.id)
    assert finished is not None
    assert finished.status == "succeeded"
    assert finished.result["segment_count"] == 1


# --- which LLM client a job runs on -------------------------------------------------
#
# Two clients, two models: ``llm`` (LLM_MODEL) for claim judging and topic extraction,
# ``script_llm`` (SCRIPT_LLM_MODEL) for writing scripts. The models below are made up
# and differ, so a job that reached for the wrong client - or one that recorded the
# wrong model - cannot pass by coincidence.

GENERAL_MODEL = "general-model-x"
SCRIPT_MODEL = "script-model-y"
QUEUED_FOR_MODEL = "queued-for-model-z"


async def _queued_script(db_session: AsyncSession):
    """A project with a verified claim and a script queued for ``QUEUED_FOR_MODEL``."""
    project, topic, claim = await _project_with_supported_claim(db_session)
    enqueued = await scripts_service.enqueue_script_generation(
        db_session,
        project_id=project.id,
        owner_id=project.owner_id,
        idempotency_key="k",
        llm_model=QUEUED_FOR_MODEL,
    )
    await db_session.commit()  # release the savepoint so the worker's own session sees it
    return project, topic, claim, enqueued


async def test_script_generation_runs_on_the_script_client_and_never_the_general_one(
    db_session, worker_sessionmaker, monkeypatch
):
    project, topic, claim, enqueued = await _queued_script(db_session)
    # Mocked (not `_idle_llm()`) so `_create_of` below can assert it was never awaited.
    general = _fake_script_llm(monkeypatch, topic_id=uuid4(), claim_id=uuid4(), model=GENERAL_MODEL)
    script = _fake_script_llm(monkeypatch, topic_id=topic.id, claim_id=claim.id, model=SCRIPT_MODEL)
    providers = WorkerProviders(
        embeddings=_idle_embeddings(),
        llm=general,
        script_llm=script,
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )

    await process_one_job(worker_sessionmaker, providers)

    general_create, script_create = _create_of(general), _create_of(script)
    general_create.assert_not_awaited()
    # One outline call plus one section call - never the general client.
    assert script_create.await_count == 2
    # SCRIPT_LLM_MODEL is the model actually asked of the provider, not merely recorded.
    assert script_create.await_args.kwargs["model"] == SCRIPT_MODEL
    finished = await jobs_repo.get_by_id(db_session, enqueued.job.id)
    assert finished is not None and finished.status == "succeeded"
    assert finished.result["llm_model"] == SCRIPT_MODEL


async def test_the_script_records_the_model_that_actually_wrote_it(
    db_session, worker_sessionmaker, monkeypatch
):
    project, topic, claim, enqueued = await _queued_script(db_session)
    queued = await scripts_repo.get_by_id(db_session, enqueued.script.id)
    assert queued is not None and queued.llm_model == QUEUED_FOR_MODEL
    script = _fake_script_llm(monkeypatch, topic_id=topic.id, claim_id=claim.id, model=SCRIPT_MODEL)
    providers = WorkerProviders(
        embeddings=_idle_embeddings(),
        llm=_idle_llm(),
        script_llm=script,
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )

    await process_one_job(worker_sessionmaker, providers)

    written = await scripts_repo.get_by_id(db_session, enqueued.script.id)
    assert written is not None
    assert written.status == "draft"
    assert written.llm_model == SCRIPT_MODEL  # what ran - not what it was queued for


async def test_a_script_that_fails_still_records_the_model_that_attempted_it(
    db_session, worker_sessionmaker, monkeypatch
):
    project, _topic, _claim, enqueued = await _queued_script(db_session)
    client = AsyncAnthropic(api_key="sk-ant-test-not-a-real-key")
    monkeypatch.setattr(
        client.messages, "create", AsyncMock(side_effect=RuntimeError("anthropic is unreachable"))
    )
    providers = WorkerProviders(
        embeddings=_idle_embeddings(),
        llm=_idle_llm(),
        script_llm=LLM(client, model=SCRIPT_MODEL),
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )

    await process_one_job(worker_sessionmaker, providers)

    failed = await scripts_repo.get_by_id(db_session, enqueued.script.id)
    assert failed is not None
    assert failed.status == "failed"
    assert failed.llm_model == SCRIPT_MODEL


async def test_topic_extraction_stays_on_the_general_client_and_never_the_script_one(
    db_session, worker_sessionmaker, monkeypatch
):
    project, seed = await _project_with_a_user_topic(db_session)
    enqueued = await topic_extraction_service.enqueue_topic_extraction(
        db_session, project_id=project.id, owner_id=project.owner_id, idempotency_key="k"
    )
    await db_session.commit()
    general = _fake_topics_llm(
        monkeypatch,
        [
            {
                "ref": "t1",
                "title": "Photosynthesis",
                "summary": "",
                "keywords": [],
                "evidence_chunk_ids": [],
                "seed_ref": str(seed.id),
            }
        ],
        model=GENERAL_MODEL,
    )
    script = _fake_script_llm(monkeypatch, topic_id=uuid4(), claim_id=uuid4(), model=SCRIPT_MODEL)
    providers = WorkerProviders(
        embeddings=_idle_embeddings(),
        llm=general,
        script_llm=script,
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )

    await process_one_job(worker_sessionmaker, providers)

    _create_of(script).assert_not_awaited()
    _create_of(general).assert_awaited_once()
    finished = await jobs_repo.get_by_id(db_session, enqueued.job.id)
    assert finished is not None and finished.status == "succeeded"
    assert finished.result["llm_model"] == GENERAL_MODEL


# --- process_one_job: synthesise_voice (Phase 8) -------------------------------------

_PIPER_VOICES_DIR = Path(__file__).resolve().parent.parent / "var" / "piper-voices"
_PIPER_VOICE_ID = "en_GB-cori-medium"


def _real_storage() -> Storage:
    settings = get_settings()
    return get_storage_client(
        endpoint_url=settings.STORAGE_ENDPOINT_URL,
        access_key_id=settings.STORAGE_ACCESS_KEY_ID,
        secret_access_key=settings.STORAGE_SECRET_ACCESS_KEY,
    )


@pytest.mark.skipif(
    not (_PIPER_VOICES_DIR / f"{_PIPER_VOICE_ID}.onnx").exists(),
    reason=f"Piper voice {_PIPER_VOICE_ID} not downloaded - run `make voices` first",
)
async def test_process_one_job_runs_the_synthesise_voice_handler(db_session, worker_sessionmaker):
    """Proves the dispatch wiring, not the pipeline itself (already covered
    in full by ``test_services_script_audio.py``) - real Piper, real local
    storage, through ``process_one_job`` exactly as the real worker calls it.
    """
    owner = await users_repo.create(db_session, email=f"{uuid4()}@example.com")
    project = await projects_repo.create(
        db_session, owner_id=owner.id, title="P", source_type="pdf", language="en-GB"
    )
    script = await scripts_repo.create(db_session, project_id=project.id, llm_model=LLM_MODEL)
    await scripts_repo.add_segments(
        db_session,
        script_id=script.id,
        segments=[
            NewScriptSegment(
                segment_index=0, narration_text="Dispatch check.", estimated_duration_ms=800
            )
        ],
    )
    approved = await scripts_repo.set_status(
        db_session, project_id=project.id, script_id=script.id, status="approved"
    )
    assert approved is not None
    enqueued = await script_audio_service.enqueue_synthesis(
        db_session,
        project_id=project.id,
        owner_id=owner.id,
        script_id=script.id,
        idempotency_key="k",
    )
    await db_session.commit()

    storage = _real_storage()
    providers = WorkerProviders(
        embeddings=_idle_embeddings(),
        llm=_idle_llm(),
        script_llm=_idle_llm(),
        storage=storage,
        voices_dir=_PIPER_VOICES_DIR,
    )

    try:
        claimed_something = await process_one_job(worker_sessionmaker, providers)

        assert claimed_something is True
        finished = await jobs_repo.get_by_id(db_session, enqueued.job.id)
        assert finished is not None
        assert finished.status == "succeeded"
        assert finished.result["ready_segment_count"] == 1
    finally:
        [audio] = await script_segment_audio_repo.list_by_script(
            db_session, project_id=project.id, script_id=script.id
        )
        if audio.storage_bucket and audio.storage_key:
            await storage.delete_object(bucket=audio.storage_bucket, key=audio.storage_key)


# --- process_one_job: generate_storyboard (Phase 9) ---------------------------------


def _fake_storyboard_llm(
    monkeypatch: Any, scenes: list[dict[str, Any]], *, model: str = LLM_MODEL
) -> LLM:
    client = AsyncAnthropic(api_key="sk-ant-test-not-a-real-key")
    message = Message(
        id="msg_1",
        content=[
            ToolUseBlock(
                type="tool_use", id="toolu_1", name="submit_scenes", input={"scenes": scenes}
            )
        ],
        model=model,
        role="assistant",
        type="message",
        usage=AnthropicUsage(input_tokens=9, output_tokens=13),
    )
    monkeypatch.setattr(client.messages, "create", AsyncMock(return_value=message))
    return LLM(client, model=model)


async def test_process_one_job_runs_the_generate_storyboard_handler(
    db_session, worker_sessionmaker, monkeypatch
):
    """Proves the dispatch wiring, not the pipeline itself (already covered in
    full by ``test_services_storyboard.py``) - through ``process_one_job``
    exactly as the real worker calls it, and on the general ``llm`` client
    (never ``script_llm``), mirroring ``test_topic_extraction_stays_on_the_general_client``.
    """
    owner = await users_repo.create(db_session, email=f"{uuid4()}@example.com")
    project = await projects_repo.create(
        db_session, owner_id=owner.id, title="P", source_type="pdf"
    )
    script = await scripts_repo.create(db_session, project_id=project.id, llm_model=LLM_MODEL)
    [segment] = await scripts_repo.add_segments(
        db_session,
        script_id=script.id,
        segments=[
            NewScriptSegment(
                segment_index=0, narration_text="Dispatch check.", estimated_duration_ms=9_000
            )
        ],
    )
    approved = await scripts_repo.set_status(
        db_session, project_id=project.id, script_id=script.id, status="approved"
    )
    assert approved is not None
    await script_segment_audio_repo.upsert(
        db_session,
        script_segment_id=segment.id,
        status="ready",
        storage_bucket=SEGMENTS_BUCKET,
        storage_key=f"k/{segment.id}",
        format="wav",
        sample_rate=22_050,
        channels=1,
        measured_duration_ms=9_000,
        voice_model="en_GB-cori-medium",
        is_temporary_voice_substitute=False,
        content_hash="h" * 64,
    )
    await scripts_repo.set_measured_duration(
        db_session, project_id=project.id, script_id=script.id, measured_duration_ms=9_000
    )
    enqueued = await storyboard_service.enqueue_storyboard_generation(
        db_session,
        project_id=project.id,
        owner_id=owner.id,
        script_id=script.id,
        idempotency_key="k",
    )
    await db_session.commit()

    general = _fake_storyboard_llm(
        monkeypatch, [{"template": "title_card", "content": {"title": "Dispatch"}}]
    )
    script_client = _fake_script_llm(
        monkeypatch, topic_id=uuid4(), claim_id=uuid4(), model=SCRIPT_MODEL
    )
    providers = WorkerProviders(
        embeddings=_idle_embeddings(),
        llm=general,
        script_llm=script_client,
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )

    claimed_something = await process_one_job(worker_sessionmaker, providers)

    assert claimed_something is True
    _create_of(script_client).assert_not_awaited()  # storyboard never runs on script_llm
    finished = await jobs_repo.get_by_id(db_session, enqueued.job.id)
    assert finished is not None
    assert finished.status == "succeeded"
    assert finished.result["outcome"] == "complete"
    scenes = await script_segment_scenes_repo.list_by_script(
        db_session, project_id=project.id, script_id=script.id
    )
    assert [s.template for s in scenes] == ["title_card"]


# --- process_one_job: extract_topics -----------------------------------------------


async def _project_with_a_user_topic(db_session: AsyncSession):
    project = await _make_project(db_session)
    seed = await project_topics_repo.create(
        db_session, project_id=project.id, title="Photosynthesis", status="accepted"
    )
    # A topic with no document is not offered: the project holds one parsed page.
    source = await uploaded_sources_repo.create(
        db_session,
        project_id=project.id,
        original_filename="notes.pdf",
        storage_bucket=UPLOADS_BUCKET,
        storage_key=f"{project.id}/{uuid4()}.pdf",
        byte_size=1024,
        checksum_sha256=uuid4().hex + uuid4().hex[:32],
    )
    await source_chunks_repo.create_many(
        db_session,
        [
            NewSourceChunk(
                source_id=source.id,
                project_id=project.id,
                chunk_index=0,
                content="Plants make food from light.",
            )
        ],
    )
    return project, seed


def test_the_worker_has_a_handler_for_each_implemented_job_kind_and_no_others():
    assert set(JOB_HANDLERS) == {
        "build_evidence",
        "generate_script",
        "extract_topics",
        "extract_claims",
        "synthesise_voice",
        "generate_storyboard",
        "render_video",
    }


async def test_process_one_job_runs_the_extract_topics_handler(
    db_session, worker_sessionmaker, monkeypatch
):
    project, seed = await _project_with_a_user_topic(db_session)
    [chunk] = await source_chunks_repo.list_by_project_in_order(db_session, project.id)
    enqueued = await topic_extraction_service.enqueue_topic_extraction(
        db_session, project_id=project.id, owner_id=project.owner_id, idempotency_key="k"
    )
    await db_session.commit()  # release the savepoint so the worker's own session sees it

    llm = _fake_topics_llm(
        monkeypatch,
        [
            {
                "ref": "t1",
                "title": "Photosynthesis",
                "summary": "How plants make food.",
                "keywords": ["light"],
                "evidence_chunk_ids": [],
                "seed_ref": str(seed.id),
            },
            {
                "ref": "t2",
                "title": "Light reactions",
                "parent_ref": "t1",
                "summary": "",
                "keywords": [],
                "evidence_chunk_ids": [str(chunk.id)],
            },
        ],
    )
    providers = WorkerProviders(
        embeddings=_idle_embeddings(),
        llm=llm,
        script_llm=_idle_llm(),
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )

    claimed_something = await process_one_job(worker_sessionmaker, providers)

    assert claimed_something is True
    finished = await jobs_repo.get_by_id(db_session, enqueued.job.id)
    assert finished is not None
    assert finished.status == "succeeded"
    assert finished.result == {
        "instructions": [],
        "mode": "pdf_keywords",
        "topic_count": 2,
        "chunks_total": 1,
        "chunks_used": 1,
        "chunks_scoped_out": 0,
        "truncated": False,
        "chars_total": finished.result["chars_total"],
        "chars_read": finished.result["chars_total"],
        "chunks_split": 0,
        "windows": 1,
        "windows_reused": 0,
        "seed_placement": "every_window",
        "duplicates_merged": 0,
        "front_matter_set_aside": [],
        "parents_repaired": 0,
        "seeds_matched": 0,
        "dropped_uncited": 0,
        "dropped_over_limit": 0,
        "replaced": False,
        "input_tokens": 11,
        "output_tokens": 22,
        "usage": usage_of("topic_extraction", 11, 22),
        "llm_model": LLM_MODEL,
    }
    stored = await project_topics_repo.list_all_by_project(db_session, project.id)
    topics = {t.title: t for t in stored}
    assert topics["Light reactions"].parent_id == seed.id
    assert topics["Light reactions"].origin == "source"


async def test_process_one_job_marks_extract_topics_failed_on_a_provider_error(
    db_session, worker_sessionmaker
):
    project, seed = await _project_with_a_user_topic(db_session)
    enqueued = await topic_extraction_service.enqueue_topic_extraction(
        db_session, project_id=project.id, owner_id=project.owner_id, idempotency_key="k"
    )
    await db_session.commit()

    client = AsyncAnthropic(api_key="sk-ant-test-not-a-real-key")
    client.messages.create = AsyncMock(  # type: ignore[method-assign]
        side_effect=RuntimeError("anthropic is unreachable")
    )
    providers = WorkerProviders(
        embeddings=_idle_embeddings(),
        llm=LLM(client, model=LLM_MODEL),
        script_llm=_idle_llm(),
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )

    claimed_something = await process_one_job(worker_sessionmaker, providers)

    assert claimed_something is True
    finished = await jobs_repo.get_by_id(db_session, enqueued.job.id)
    assert finished is not None
    assert finished.status == "failed"
    assert finished.error == job_errors.GENERIC_ERROR
    assert "unreachable" not in finished.error
    assert finished.finished_at is not None
    # The user's own topic is exactly as it was.
    stored = await project_topics_repo.list_all_by_project(db_session, project.id)
    assert [t.id for t in stored] == [seed.id]


async def test_process_one_job_marks_a_corrupt_extract_topics_payload_failed_without_crashing(
    db_session, worker_sessionmaker
):
    project = await _make_project(db_session)
    job = await jobs_repo.create(db_session, project_id=project.id, kind="extract_topics")
    await db_session.commit()

    providers = _idle_providers()
    claimed_something = await process_one_job(worker_sessionmaker, providers)

    assert claimed_something is True
    finished = await jobs_repo.get_by_id(db_session, job.id)
    assert finished is not None
    assert finished.status == "failed"
    assert "project_id" in finished.error
    assert finished.finished_at is not None


# --- process_one_job: extract_claims (Phase 6) --------------------------------------


async def test_process_one_job_runs_the_extract_claims_handler(
    db_session, worker_sessionmaker, monkeypatch
):
    project, seed = await _project_with_a_user_topic(db_session)
    enqueued = await claim_extraction_service.enqueue_claim_extraction(
        db_session, project_id=project.id, owner_id=project.owner_id, idempotency_key="k"
    )
    await db_session.commit()  # release the savepoint so the worker's own session sees it

    llm = _fake_claims_llm(
        monkeypatch, [{"text": "Photosynthesis converts light energy into chemical energy."}]
    )
    providers = WorkerProviders(
        embeddings=_fake_embeddings(monkeypatch),
        llm=llm,
        script_llm=_idle_llm(),
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )

    claimed_something = await process_one_job(worker_sessionmaker, providers)

    assert claimed_something is True
    finished = await jobs_repo.get_by_id(db_session, enqueued.job.id)
    assert finished is not None
    assert finished.status == "succeeded"
    assert finished.result == {
        "topics_eligible": 1,
        "topics_processed": 1,
        "topics_skipped_already_extracted": 0,
        "topics_failed": 0,
        "candidates_generated": 1,
        "claims_verified": 1,
        # No source material is indexed for this project, so the claim is
        # correctly "unsupported" - the same "no candidates" outcome a
        # hand-typed claim against an unindexed project would get.
        "claims_by_status": {"unsupported": 1},
        "failures": [],
        "replace": False,
        "input_tokens": 5,
        "output_tokens": 7,
        "usage": usage_of("claim_extraction", 5, 7),
        "embedding_model": EMBEDDING_MODEL,
        "llm_model": LLM_MODEL,
    }
    claims = await claim_verifications_repo.list_by_project(
        db_session, project.id, topic_id=seed.id
    )
    [claim] = claims.items
    assert claim.claim_text == "Photosynthesis converts light energy into chemical energy."
    assert claim.status == "unsupported"
    assert claim.topic_id == seed.id


async def test_process_one_job_marks_extract_claims_failed_on_a_provider_error(
    db_session, worker_sessionmaker
):
    project, seed = await _project_with_a_user_topic(db_session)
    enqueued = await claim_extraction_service.enqueue_claim_extraction(
        db_session, project_id=project.id, owner_id=project.owner_id, idempotency_key="k"
    )
    await db_session.commit()

    client = AsyncAnthropic(api_key="sk-ant-test-not-a-real-key")
    client.messages.create = AsyncMock(  # type: ignore[method-assign]
        side_effect=RuntimeError("anthropic is unreachable")
    )
    providers = WorkerProviders(
        embeddings=_idle_embeddings(),
        llm=LLM(client, model=LLM_MODEL),
        script_llm=_idle_llm(),
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )

    claimed_something = await process_one_job(worker_sessionmaker, providers)

    assert claimed_something is True
    finished = await jobs_repo.get_by_id(db_session, enqueued.job.id)
    assert finished is not None
    assert finished.status == "failed"
    assert "unreachable" not in finished.error
    assert "every eligible topic" in finished.error
    assert finished.finished_at is not None
    # Nothing was verified - the user's own topic has no claims recorded.
    claims = await claim_verifications_repo.list_by_project(db_session, project.id)
    assert claims.items == []


async def test_process_one_job_marks_a_corrupt_extract_claims_payload_failed_without_crashing(
    db_session, worker_sessionmaker
):
    project = await _make_project(db_session)
    job = await jobs_repo.create(db_session, project_id=project.id, kind="extract_claims")
    await db_session.commit()

    providers = _idle_providers()
    claimed_something = await process_one_job(worker_sessionmaker, providers)

    assert claimed_something is True
    finished = await jobs_repo.get_by_id(db_session, job.id)
    assert finished is not None
    assert finished.status == "failed"
    assert "project_id" in finished.error
    assert finished.finished_at is not None


# --- process_one_job: unknown job kind ----------------------------------------------


async def test_process_one_job_marks_an_unknown_job_kind_failed_without_crashing(
    db_session, worker_sessionmaker
):
    # ``parse_source`` is a valid ``jobs.kind`` with no handler registered - the
    # case this test is about. (It used ``extract_topics`` and then ``render_video``
    # until those gained real handlers; any still-unimplemented kind exercises the
    # same path.)
    project = await _make_project(db_session)
    job = await jobs_repo.create(db_session, project_id=project.id, kind="parse_source")
    await db_session.commit()

    providers = _idle_providers()
    claimed_something = await process_one_job(worker_sessionmaker, providers)

    assert claimed_something is True
    finished = await jobs_repo.get_by_id(db_session, job.id)
    assert finished is not None
    assert finished.status == "failed"
    assert "parse_source" in finished.error
    assert finished.finished_at is not None


# --- process_one_job: the last-resort crash branch ------------------------------------
#
# Every run_*_job catches its own failures, so a handler that *raises* means
# something unexpected (a dropped connection, a bug). The job must still end up
# terminal - and what its owner can read must be a message written for them, not
# the exception's own text.


@pytest.mark.parametrize(
    ("make_exc", "expected"),
    [
        (leaky_db_error, job_errors.DATABASE_ERROR),
        (lambda: leaky_anthropic(401), provider_errors.NOT_AUTHORISED),
        (
            lambda: RuntimeError("password=hunter2 at /srv/app/worker.py"),
            job_errors.GENERIC_ERROR,
        ),
    ],
    ids=["database", "provider", "unexpected"],
)
async def test_a_crashing_handler_still_ends_the_job_failed_with_a_safe_message(
    db_session, worker_sessionmaker, monkeypatch, make_exc, expected
):
    project = await _make_project(db_session)
    job = await jobs_repo.create(db_session, project_id=project.id, kind="extract_topics")
    await db_session.commit()

    async def crashes(session, providers, job_id, sessionmaker):
        raise make_exc()

    monkeypatch.setitem(JOB_HANDLERS, "extract_topics", crashes)
    providers = _idle_providers()

    claimed_something = await process_one_job(worker_sessionmaker, providers)

    assert claimed_something is True
    finished = await jobs_repo.get_by_id(db_session, job.id)
    assert finished is not None
    assert finished.status == "failed" and finished.finished_at is not None
    assert finished.error == expected
    assert_clean(finished.error)


# --- the project's status follows the worker ---------------------------------------------
#
# ``projects.status`` is recomputed whenever a job is queued or ends (see
# ``test_project_status_lifecycle.py`` for the rule). What matters here is that the
# worker's own writes - success, a handled failure, an unhandled kind, a crash - all reach it.


async def _status_of(db_session: AsyncSession, project) -> str:
    fresh = await projects_repo.get_by_id(db_session, project.id)
    assert fresh is not None
    return fresh.status


async def test_a_project_is_processing_until_the_worker_finishes_its_job_then_ready(
    db_session, worker_sessionmaker, monkeypatch
):
    project = await _make_project(db_session)
    source = await _make_source_with_chunks(db_session, project, num_chunks=1)
    await evidence_service.enqueue_indexing_job(
        db_session, project_id=project.id, source_id=source.id
    )
    await db_session.commit()
    assert await _status_of(db_session, project) == "processing"

    providers = WorkerProviders(
        embeddings=_fake_embeddings(monkeypatch),
        llm=_idle_llm(),
        script_llm=_idle_llm(),
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )
    await process_one_job(worker_sessionmaker, providers)

    assert await _status_of(db_session, project) == "ready"


async def test_a_handled_provider_failure_leaves_the_project_failed(
    db_session, worker_sessionmaker
):
    project = await _make_project(db_session)
    source = await _make_source_with_chunks(db_session, project, num_chunks=1)
    await evidence_service.enqueue_indexing_job(
        db_session, project_id=project.id, source_id=source.id
    )
    await db_session.commit()

    client = AsyncOpenAI(api_key="sk-test-not-a-real-key")

    async def _boom(**_kwargs):
        raise RuntimeError("openai is unreachable")

    client.embeddings.create = _boom  # type: ignore[method-assign]
    providers = WorkerProviders(
        embeddings=Embeddings(client, model=EMBEDDING_MODEL),
        llm=_idle_llm(),
        script_llm=_idle_llm(),
        storage=_idle_storage(),
        voices_dir=_IDLE_VOICES_DIR,
    )

    await process_one_job(worker_sessionmaker, providers)

    assert await _status_of(db_session, project) == "failed"


async def test_a_job_kind_with_no_handler_leaves_the_project_failed(
    db_session, worker_sessionmaker
):
    project = await _make_project(db_session)
    await jobs_repo.create(db_session, project_id=project.id, kind="render_video")
    await db_session.commit()
    assert await _status_of(db_session, project) == "processing"

    await process_one_job(worker_sessionmaker, _idle_providers())

    assert await _status_of(db_session, project) == "failed"


async def test_a_crashing_handler_leaves_the_project_failed_not_stuck_processing(
    db_session, worker_sessionmaker, monkeypatch
):
    project = await _make_project(db_session)
    await jobs_repo.create(db_session, project_id=project.id, kind="extract_topics")
    await db_session.commit()

    async def crashes(session, providers, job_id, sessionmaker):
        raise RuntimeError("the connection dropped")

    monkeypatch.setitem(JOB_HANDLERS, "extract_topics", crashes)

    await process_one_job(worker_sessionmaker, _idle_providers())

    assert await _status_of(db_session, project) == "failed"


# --- real concurrency: FOR UPDATE SKIP LOCKED actually prevents a double claim -----


async def test_claim_next_is_never_won_by_two_concurrent_claimants():
    """Two independent connections racing ``claim_next`` against the same
    single queued job must never both win it - exactly the scenario
    ``FOR UPDATE SKIP LOCKED`` exists to prevent, and the one thing the
    savepoint-sharing ``worker_sessionmaker`` fixture above cannot exercise
    (it's one connection, so its statements are already serialised).
    Follows ``test_session_commit.py``'s real-engine, real-commit, manual
    cleanup pattern rather than the transactional ``db_session`` fixture.
    """
    engine = get_engine()
    sessionmaker = get_sessionmaker()

    async with sessionmaker() as setup_session:
        owner = await users_repo.create(setup_session, email=f"{uuid4()}@example.com")
        project = await projects_repo.create(
            setup_session, owner_id=owner.id, title="P", source_type="pdf"
        )
        job = await jobs_repo.create(setup_session, project_id=project.id, kind="build_evidence")
        await setup_session.commit()

    try:

        async def _claim() -> jobs_repo.JobRecord | None:
            async with sessionmaker() as session:
                claimed = await jobs_repo.claim_next(session)
                await session.commit()
                return claimed

        results = await asyncio.gather(_claim(), _claim())

        winners = [r for r in results if r is not None]
        assert len(winners) == 1
        assert winners[0].id == job.id
    finally:
        async with engine.begin() as cleanup_conn:
            await cleanup_conn.execute(jobs_table.delete().where(jobs_table.c.id == job.id))
            await cleanup_conn.execute(
                projects_table.delete().where(projects_table.c.id == project.id)
            )
            await cleanup_conn.execute(users_table.delete().where(users_table.c.id == owner.id))
        await dispose_engine()
        session_module._sessionmaker = None
