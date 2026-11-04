from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, StrictFloat
from sqlalchemy import select

from app.config import get_settings
from app.dependencies import SessionDep, WorkspaceDep
from app.models.embedding import EmbeddingRun
from app.models.v0 import Document, Job
from app.routers.planning import commit
from app.services import embeddings, knowledge
from app.services.common import fail, row, scoped, space_lock
from app.services.objects import LocalObjectStore


class EmbeddingRequest(BaseModel):
    consent_external_processing: bool = False


router = APIRouter(prefix="/v1/workspaces/{workspace_id}", tags=["knowledge"])


@router.post("/documents")
def upload(
    context: WorkspaceDep,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form(min_length=1, max_length=100)],
):
    if not (file.filename or "").lower().endswith((".txt", ".md")) or not title.strip():
        fail("TEXT_ONLY", "资料仅支持TXT/Markdown，标题不能为空")
    content = file.file.read(get_settings().max_upload_bytes + 1)
    return commit(
        session, lambda: knowledge.ingest(session, context.workspace_id, title.strip(), content)
    )


@router.get("/documents")
def documents(context: WorkspaceDep, session: SessionDep):
    return [
        row(d)
        for d in session.scalars(
            select(Document)
            .where(Document.workspace_id == context.workspace_id)
            .order_by(Document.created_at.desc())
        )
    ]


@router.delete("/documents/{document_id}")
def remove(document_id: UUID, context: WorkspaceDep, session: SessionDep):
    return commit(
        session, lambda: knowledge.delete_document(session, context.workspace_id, document_id)
    )


@router.get("/documents/{document_id}/download")
def download(document_id: UUID, context: WorkspaceDep, session: SessionDep):
    document = scoped(session, Document, context.workspace_id, document_id)
    if document.deleted_at or not document.object_key:
        fail("SOURCE_DELETED", "资料正文已删除或不可访问", 404)
    return Response(
        LocalObjectStore().read(document.object_key, document.sha256),
        media_type="application/octet-stream",
        headers={"Content-Disposition": 'attachment; filename="source.txt"'},
    )


@router.get("/jobs")
def jobs(context: WorkspaceDep, session: SessionDep):
    return [
        row(j)
        for j in session.scalars(
            select(Job)
            .where(Job.workspace_id == context.workspace_id)
            .order_by(Job.created_at.desc())
            .limit(100)
        )
    ]


@router.post("/jobs/{job_id}/retry")
def retry(job_id: UUID, context: WorkspaceDep, session: SessionDep):
    def operation():
        space_lock(session, context.workspace_id)
        job = scoped(session, Job, context.workspace_id, job_id)
        if job.status != "failed":
            fail("JOB_NOT_FAILED", "只有失败任务可以重试")
        document = scoped(session, Document, context.workspace_id, job.document_id)
        if document.deleted_at and job.kind != "delete":
            fail("SOURCE_DELETED", "已删除资料不能重新导入")
        job.status, job.attempts, job.error = "queued", 0, None
        session.flush()
        return row(job)

    return commit(session, operation)


@router.get("/search")
def search(
    context: WorkspaceDep,
    session: SessionDep,
    q: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
):
    if not q.strip():
        fail("QUERY_EMPTY", "请输入关键词")
    return knowledge.search(session, context.workspace_id, q.strip(), limit)


@router.post("/documents/{document_id}/embeddings", status_code=202)
def embed(document_id: UUID, body: EmbeddingRequest, context: WorkspaceDep, session: SessionDep):
    return commit(
        session,
        lambda: embeddings.enqueue(
            session,
            context.workspace_id,
            document_id,
            body.consent_external_processing,
        ),
    )


@router.get("/documents/{document_id}/embeddings")
def embedding_history(document_id: UUID, context: WorkspaceDep, session: SessionDep):
    scoped(session, Document, context.workspace_id, document_id)
    return [
        embeddings.public(run)
        for run in session.scalars(
            select(EmbeddingRun)
            .where(
                EmbeddingRun.workspace_id == context.workspace_id,
                EmbeddingRun.document_id == document_id,
            )
            .order_by(EmbeddingRun.created_at.desc())
            .limit(50)
        )
    ]


class VectorSearchRequest(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)
    vector: list[StrictFloat] = Field(min_length=1, max_length=8192)
    limit: int = Field(default=20, ge=1, le=100)


@router.post("/search/vector")
def search_vector(body: VectorSearchRequest, context: WorkspaceDep, session: SessionDep):
    try:
        config = embeddings.EmbeddingSettings().snapshot()
    except ValueError:
        fail("EMBEDDING_CONFIG", "请先配置有效的Embedding模型和维度", 503)
    try:
        return embeddings.vector_search(
            session, context.workspace_id, body.vector, config, body.limit
        )
    except ValueError:
        fail("VECTOR_INVALID", "查询向量必须匹配当前模型维度且为非零有限数值")
