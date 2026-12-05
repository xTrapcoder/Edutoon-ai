"""``/v1/projects/{project_id}/sources`` - PDF or PowerPoint (``.pptx``) upload onto a project.

``project_id`` ownership is checked first on every route (rule 9: a project
the caller doesn't own looks exactly like one that doesn't exist - 404,
never 403). The upload itself requires an ``Idempotency-Key`` header
(rule 8; one to 255 characters, otherwise 422) and dedupes through
``services/idempotency.py`` exactly like ``routers/projects.py``: a repeat of
the same (caller, method, path, key) replays the original response instead of
re-uploading, while a real second upload of the same file content (a different
key, same checksum) is turned into a 409 by the
``uq_uploaded_sources_project_id_checksum_sha256`` constraint via
``core/errors.py``. The upload's transaction is committed before its result is
cached or returned (``commit=session.commit``); the session dependency would
otherwise commit only after the response has been sent. The stored object's key
is derived from the file's checksum, so a retry after a failed commit writes to
the same key rather than leaving a second object behind.
"""

from __future__ import annotations

from typing import Annotated, Any, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, File, Request, UploadFile, status
from fastapi.exceptions import RequestValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from edutoon.api.dependencies import IdempotencyKey, RedisDep, StorageDep, get_current_user
from edutoon.api.policies import require_member_for_project
from edutoon.api.schemas.jobs import JobResponse
from edutoon.api.schemas.source_chunks import SourceChunkListResponse, SourceChunkResponse
from edutoon.api.schemas.uploaded_sources import (
    PastedTextRequest,
    UploadedSourceListResponse,
    UploadedSourceResponse,
)
from edutoon.core.config import get_settings
from edutoon.core.errors import PayloadTooLargeError
from edutoon.core.pagination import DEFAULT_PAGE_SIZE
from edutoon.db.session import get_session
from edutoon.services import evidence as evidence_service
from edutoon.services import idempotency as idempotency_service
from edutoon.services import projects as projects_service
from edutoon.services import source_chunks as source_chunks_service
from edutoon.services import uploaded_sources as uploaded_sources_service
from edutoon.services.users import UserRecord

router = APIRouter(
    prefix="/projects/{project_id}/sources",
    tags=["uploaded-sources"],
    dependencies=[Depends(require_member_for_project)],
)

CurrentUser = Annotated[UserRecord, Depends(get_current_user)]
Session = Annotated[AsyncSession, Depends(get_session)]

_ALLOWED_FORM_FIELDS = {"file"}
_PDF_CONTENT_TYPE = "application/pdf"
_PPTX_CONTENT_TYPE = uploaded_sources_service.PPTX_CONTENT_TYPE
_LEGACY_PPT_CONTENT_TYPE = "application/vnd.ms-powerpoint"
# What a browser may call a .pptx it does not recognise; the file's own bytes still decide.
_GENERIC_CONTENT_TYPES = {
    "",
    "application/octet-stream",
    "application/zip",
    "application/x-zip-compressed",
}
_KIND_LABEL = {"pdf": "a PDF", "pptx": "a PowerPoint (.pptx) presentation"}


def _declared_kind(content_type: str | None, filename: str) -> str:
    """The kind of file the client says this is, or a 422: ``pdf`` or ``pptx``."""
    name = filename.strip().lower()
    declared = (content_type or "").lower()
    if declared == _LEGACY_PPT_CONTENT_TYPE or name.endswith(".ppt"):
        _raise_validation_error(
            "file",
            "Older .ppt files are not supported. Open it in PowerPoint and save it as .pptx.",
            "content_type_error",
        )
    if declared == _PDF_CONTENT_TYPE:
        return "pdf"
    if declared == _PPTX_CONTENT_TYPE or (
        declared in _GENERIC_CONTENT_TYPES and name.endswith(".pptx")
    ):
        return "pptx"
    _raise_validation_error(
        "file", "Only PDF and PowerPoint (.pptx) uploads are accepted.", "content_type_error"
    )


def _raise_validation_error(field: str, msg: str, error_type: str = "value_error") -> NoReturn:
    """Multipart bodies aren't Pydantic-validated, so this is the hand-rolled
    equivalent of a field validator - it produces the exact same 422 shape
    FastAPI gives a malformed JSON body (see ``ProjectCreateRequest``),
    rather than the 400 that ``core.errors.ValidationError`` maps to (that
    class is for deeper domain checks, e.g. a pagination ``limit``, not
    "the request itself is malformed").
    """
    raise RequestValidationError([{"loc": ("body", field), "msg": msg, "type": error_type}])


def _reject_unknown_form_fields(field_names: set[str]) -> None:
    """Rule 10's "unknown fields -> 422" for a multipart body: any field
    beyond ``file``.
    """
    unknown = field_names - _ALLOWED_FORM_FIELDS
    if unknown:
        raise RequestValidationError(
            [
                {
                    "loc": ("body", field),
                    "msg": "Extra inputs are not permitted",
                    "type": "extra_forbidden",
                }
                for field in sorted(unknown)
            ]
        )


@router.post("", status_code=status.HTTP_201_CREATED)
async def upload_source(
    request: Request,
    project_id: UUID,
    current_user: CurrentUser,
    session: Session,
    redis: RedisDep,
    storage: StorageDep,
    idempotency_key: IdempotencyKey,
    file: Annotated[UploadFile, File()],
) -> UploadedSourceResponse:
    form = await request.form()
    _reject_unknown_form_fields(set(form.keys()))

    project = await projects_service.get_project(
        session, project_id=project_id, owner_id=current_user.id
    )
    # A Keywords Only project takes no file: refused before the body is read or anything stored.
    uploaded_sources_service.ensure_accepts_file_upload(project.source_type)

    filename = file.filename
    if not filename or not filename.strip():
        _raise_validation_error("file", "A filename is required.", "missing")
    declared_kind = _declared_kind(file.content_type, filename)
    content_type = _PDF_CONTENT_TYPE if declared_kind == "pdf" else _PPTX_CONTENT_TYPE

    settings = get_settings()
    # The body was already refused if it declared more than the limit (api.middleware); this is
    # the per-file check, and it never reads more than one byte past the limit into memory.
    limit_mb = settings.MAX_UPLOAD_BYTES / (1024 * 1024)
    too_large = PayloadTooLargeError(
        f"This file is larger than the {limit_mb:g} MB upload limit "
        f"({settings.MAX_UPLOAD_BYTES:,} bytes). Choose a smaller file, or split the document."
    )
    if file.size is not None and file.size > settings.MAX_UPLOAD_BYTES:
        raise too_large
    content = await file.read(settings.MAX_UPLOAD_BYTES + 1)
    if len(content) > settings.MAX_UPLOAD_BYTES:
        raise too_large
    if uploaded_sources_service.detect_kind(content) != declared_kind:
        _raise_validation_error(
            "file", f"File does not look like {_KIND_LABEL[declared_kind]}.", "value_error"
        )
    if declared_kind == "pdf":
        # Independent of the size limit: counted from the PDF itself, before it is stored.
        uploaded_sources_service.ensure_within_page_limit(content, max_pages=settings.MAX_PDF_PAGES)

    async def _execute() -> tuple[int, Any]:
        source = await uploaded_sources_service.upload_source(
            session,
            storage,
            project_id=project_id,
            uploader_id=current_user.id,
            original_filename=filename,
            content_type=content_type,
            content=content,
            bucket=settings.BUCKET_UPLOADS,
            max_pages=settings.MAX_PDF_PAGES,
            max_slides=settings.MAX_DECK_SLIDES,
            project_source_type=project.source_type,
        )
        return status.HTTP_201_CREATED, UploadedSourceResponse.from_record(source).model_dump(
            mode="json"
        )

    _, response_body = await idempotency_service.run_with_idempotency(
        redis,
        owner_id=current_user.id,
        method="POST",
        path=request.url.path,
        idempotency_key=idempotency_key,
        handler=_execute,
        commit=session.commit,
    )
    return UploadedSourceResponse.model_validate(response_body)


@router.post("/text", status_code=status.HTTP_201_CREATED)
async def paste_text_source(
    request: Request,
    project_id: UUID,
    body: PastedTextRequest,
    current_user: CurrentUser,
    session: Session,
    redis: RedisDep,
    storage: StorageDep,
    idempotency_key: IdempotencyKey,
) -> UploadedSourceResponse:
    """Add text the owner pasted as the source of a ``text`` project. It is cleaned, cut into
    chunks and indexed exactly like a PDF's pages, so every later stage - topics, claim
    verification, script - checks against it. A project that is not a ``text`` project is a 409;
    text too short, too long or without words is a 400; identical text sent twice is a 409."""
    project = await projects_service.get_project(
        session, project_id=project_id, owner_id=current_user.id
    )
    settings = get_settings()

    async def _execute() -> tuple[int, Any]:
        source = await uploaded_sources_service.upload_pasted_text(
            session,
            storage,
            project_id=project_id,
            project_source_type=project.source_type,
            uploader_id=current_user.id,
            title=body.title,
            text=body.text,
            bucket=settings.BUCKET_UPLOADS,
        )
        return status.HTTP_201_CREATED, UploadedSourceResponse.from_record(source).model_dump(
            mode="json"
        )

    _, response_body = await idempotency_service.run_with_idempotency(
        redis,
        owner_id=current_user.id,
        method="POST",
        path=request.url.path,
        idempotency_key=idempotency_key,
        handler=_execute,
        commit=session.commit,
    )
    return UploadedSourceResponse.model_validate(response_body)


@router.post("/{source_id}/index", status_code=status.HTTP_202_ACCEPTED)
async def retry_source_indexing(
    request: Request,
    project_id: UUID,
    source_id: UUID,
    current_user: CurrentUser,
    session: Session,
    redis: RedisDep,
    idempotency_key: IdempotencyKey,
) -> JobResponse:
    """Retry a source's *failed* indexing (embedding). The job keeps its identity and only the
    chunks still missing a vector are embedded, so a retry never duplicates work or evidence.
    A source that is still being indexed, or already is, is a 409. Two-level ownership check
    (rule 9), like ``GET .../chunks``; needs an ``Idempotency-Key`` (rule 8)."""
    await projects_service.get_project(session, project_id=project_id, owner_id=current_user.id)
    await uploaded_sources_service.get_uploaded_source_for_project(
        session, source_id=source_id, project_id=project_id
    )

    async def _execute() -> tuple[int, Any]:
        job = await evidence_service.retry_indexing_job(
            session, project_id=project_id, source_id=source_id
        )
        return status.HTTP_202_ACCEPTED, JobResponse.from_record(job).model_dump(mode="json")

    _, response_body = await idempotency_service.run_with_idempotency(
        redis,
        owner_id=current_user.id,
        method="POST",
        path=request.url.path,
        idempotency_key=idempotency_key,
        handler=_execute,
        commit=session.commit,
    )
    return JobResponse.model_validate(response_body)


@router.get("")
async def list_sources(
    project_id: UUID,
    current_user: CurrentUser,
    session: Session,
    limit: int = DEFAULT_PAGE_SIZE,
    cursor: str | None = None,
) -> UploadedSourceListResponse:
    await projects_service.get_project(session, project_id=project_id, owner_id=current_user.id)

    page = await uploaded_sources_service.list_uploaded_sources(
        session, project_id, limit=limit, cursor=cursor
    )
    return UploadedSourceListResponse(
        items=[UploadedSourceResponse.from_record(source) for source in page.items],
        next_cursor=page.next_cursor,
    )


@router.get("/{source_id}/chunks")
async def list_source_chunks(
    project_id: UUID,
    source_id: UUID,
    current_user: CurrentUser,
    session: Session,
) -> SourceChunkListResponse:
    """The parsed result of a source, in document order - read-only, for
    verifying the pipeline actually produced the chunks it claims to
    (``uploaded_sources.status`` and ``page_count``). Two-level ownership
    check (rule 9): the project must belong to the caller, and the source
    must belong to that project - either mismatch looks like a 404, never
    a 403.
    """
    await projects_service.get_project(session, project_id=project_id, owner_id=current_user.id)
    await uploaded_sources_service.get_uploaded_source_for_project(
        session, source_id=source_id, project_id=project_id
    )

    chunks = await source_chunks_service.list_source_chunks_in_order(session, source_id)
    return SourceChunkListResponse(
        items=[SourceChunkResponse.from_record(chunk) for chunk in chunks]
    )
