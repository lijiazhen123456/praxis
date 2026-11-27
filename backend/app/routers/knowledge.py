from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, File, Form, Query, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictFloat
from sqlalchemy import select

from app.dependencies import SessionDep, WorkspaceDep
from app.models.embedding import EmbeddingRun
from app.models.learning import LearningPlan, LearningSource
from app.models.v0 import Document, DocumentFileVersion, Job
from app.routers.planning import commit
from app.services import document_text, embeddings, knowledge
from app.services.common import fail, row, scoped, space_lock
from app.services.objects import stream_object


class EmbeddingRequest(BaseModel):
    consent_external_processing: bool = False


class CopyDocumentRequest(BaseModel):
    destination_workspace_id: UUID


class RestoreDocumentRequest(BaseModel):
    expected_revision: int = Field(ge=1)


router = APIRouter(prefix="/v1/workspaces/{workspace_id}", tags=["knowledge"])


@router.post("/documents")
def upload(
    context: WorkspaceDep,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form(min_length=1, max_length=100)],
):
    filename = document_text.filename_for_upload(file.filename)
    if not title.strip():
        fail("DOCUMENT_TITLE", "标题不能为空")
    return commit(
        session,
        lambda: knowledge.ingest_file(
            session, context.workspace_id, title.strip(), file.file, filename
        ),
    )


@router.get("/documents")
def documents(context: WorkspaceDep, session: SessionDep):
    scope = (
        LearningPlan.workspace_id == context.workspace_id,
        LearningPlan.actor_id == context.user_id,
    )
    plans = list(session.scalars(select(LearningPlan).where(*scope)))
    by_generated_name = {
        f"exam-{plan.id}-stage-{index + 1}.md": plan
        for plan in plans
        if plan.kind == "exam"
        for index, _ in enumerate((plan.curriculum or {}).get("stages", []))
    }
    by_file = {}
    for digest, filename, plan in session.execute(
        select(LearningSource.sha256, LearningSource.filename, LearningPlan)
        .join(LearningPlan, LearningSource.plan_id == LearningPlan.id)
        .where(LearningSource.workspace_id == context.workspace_id, *scope)
    ):
        by_file.setdefault((digest, filename), {})[plan.id] = plan

    result = []
    for document in session.scalars(
        select(Document)
        .where(
            Document.workspace_id == context.workspace_id,
        )
        .order_by(Document.created_at.desc())
    ):
        associated = dict(by_file.get((document.sha256, document.original_filename), {}))
        generated = by_generated_name.get(document.original_filename)
        if generated and document.title.startswith("备考知识 · "):
            associated[generated.id] = generated
        result.append(
            {
                **row(document),
                "learning_plans": [
                    {"id": str(plan.id), "title": plan.title, "kind": plan.kind}
                    for plan in sorted(associated.values(), key=lambda item: (item.title, item.id))
                ],
            }
        )
    return result


@router.post("/documents/{document_id}/reparse", status_code=202)
def reparse(document_id: UUID, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: knowledge.reparse(session, context.workspace_id, document_id))


@router.post("/documents/{document_id}/copy", status_code=202)
def copy_document(
    document_id: UUID, body: CopyDocumentRequest, context: WorkspaceDep, session: SessionDep
):
    return commit(
        session,
        lambda: knowledge.copy_document(
            session, context, document_id, body.destination_workspace_id
        ),
    )


@router.delete("/documents/{document_id}")
def remove(document_id: UUID, context: WorkspaceDep, session: SessionDep):
    return commit(
        session, lambda: knowledge.delete_document(session, context.workspace_id, document_id)
    )


@router.get("/documents/{document_id}/versions")
def document_versions(document_id: UUID, context: WorkspaceDep, session: SessionDep):
    document = knowledge.live_document(session, context.workspace_id, document_id)
    versions = knowledge.file_versions(document).order_by(DocumentFileVersion.revision.desc())
    items = []
    for version, state in session.execute(
        versions.outerjoin(Job, Job.file_version_id == DocumentFileVersion.id).add_columns(
            Job.status
        )
    ):
        public = row(version)
        public.pop("object_key")
        items.append({**public, "job_status": state})
    if not items:
        items.append(
            {
                "revision": document.file_revision,
                "sha256": document.sha256,
                "original_filename": document.original_filename,
                "published_at": document.created_at,
            }
        )
    return {"active_revision": document.file_revision, "items": items}


@router.post("/documents/{document_id}/versions", status_code=202)
def update_document_file(
    document_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    expected_revision: Annotated[int, Form(ge=1)],
):
    filename = document_text.filename_for_upload(file.filename)
    return commit(
        session,
        lambda: knowledge.stage_file(
            session, context, document_id, expected_revision, stream=file.file, filename=filename
        ),
    )


@router.post("/documents/{document_id}/versions/{revision}/restore", status_code=202)
def restore_document_file(
    document_id: UUID,
    revision: int,
    body: RestoreDocumentRequest,
    context: WorkspaceDep,
    session: SessionDep,
):
    return commit(
        session,
        lambda: knowledge.stage_file(
            session, context, document_id, body.expected_revision, restore=revision
        ),
    )


@router.get("/documents/{document_id}/versions/{revision}/download")
def download_document_version(
    document_id: UUID, revision: int, context: WorkspaceDep, session: SessionDep
):
    document = knowledge.live_document(session, context.workspace_id, document_id)
    if revision == document.file_revision:
        return original_response(document)
    version = session.scalar(
        knowledge.file_versions(document).where(DocumentFileVersion.revision == revision)
    )
    if version is None or version.published_at is None or not version.object_key:
        fail("FILE_VERSION_UNAVAILABLE", "历史原文不可访问", 404)
    return original_response(version)


@router.get("/documents/{document_id}/download")
def download(document_id: UUID, context: WorkspaceDep, session: SessionDep):
    document = scoped(session, Document, context.workspace_id, document_id)
    if document.deleted_at or not document.object_key:
        fail("SOURCE_DELETED", "资料正文已删除或不可访问", 404)
    return original_response(document)


def original_response(document):
    filename = quote(document.original_filename or "source.txt", safe="")
    return StreamingResponse(
        stream_object(document.object_key, document.sha256),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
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
        if job.kind == "ingest" and knowledge.pending_ingest(
            session, context.workspace_id, document.id
        ):
            fail("JOB_IN_PROGRESS", "该资料已有解析任务正在排队或运行", 409)
        if job.file_version_id:
            candidate = session.get(DocumentFileVersion, job.file_version_id)
            if candidate.based_on != document.file_revision or candidate.published_at:
                fail("FILE_VERSION_CONFLICT", "此版本基于旧原件，请从当前版本重新提交", 409)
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


class EmbeddingResumeRequest(EmbeddingRequest):
    acknowledge_unknown_batch: bool = False


@router.post("/documents/{document_id}/embeddings/{run_id}/resume", status_code=202)
def resume_embedding(
    document_id: UUID,
    run_id: UUID,
    body: EmbeddingResumeRequest,
    context: WorkspaceDep,
    session: SessionDep,
):
    return commit(
        session,
        lambda: embeddings.resume(
            session,
            context.workspace_id,
            document_id,
            run_id,
            body.consent_external_processing,
            body.acknowledge_unknown_batch,
        ),
    )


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


class HybridSearchRequest(VectorSearchRequest):
    query: str = Field(min_length=1, max_length=500)


@router.post("/search/hybrid")
def search_hybrid(body: HybridSearchRequest, context: WorkspaceDep, session: SessionDep):
    from app.services import retrieval

    if not body.query.strip():
        fail("QUERY_EMPTY", "请输入查询内容")
    try:
        config = embeddings.EmbeddingSettings().snapshot()
    except ValueError:
        fail("EMBEDDING_CONFIG", "请先配置有效的Embedding模型和维度", 503)
    try:
        return retrieval.search(
            session, context.workspace_id, body.query.strip(), body.vector, config, body.limit
        )
    except ValueError:
        fail("VECTOR_INVALID", "查询向量必须匹配当前模型维度且为非零有限数值")


class NaturalSearchRequest(BaseModel):
    request_id: UUID
    query: str = Field(min_length=1, max_length=500)
    previous_answer_id: UUID | None = None
    consent_external_processing: bool = False


@router.post("/search/runs", status_code=202)
def start_search(body: NaturalSearchRequest, context: WorkspaceDep, session: SessionDep):
    from app.services import knowledge_ai, search_runs

    query = body.query
    if body.previous_answer_id is not None and body.consent_external_processing:
        query = knowledge_ai.followup_query(
            session, context.workspace_id, body.previous_answer_id, query, actor_id=context.user_id
        )

    return commit(
        session,
        lambda: search_runs.enqueue(
            session,
            context.workspace_id,
            context.user_id,
            body.request_id,
            query,
            body.consent_external_processing,
            body.previous_answer_id,
        ),
    )


@router.get("/search/runs/{run_id}")
def search_status(
    run_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
    min_similarity: Annotated[float, Query(ge=-1, le=1)] = 0.35,
):
    from app.services import search_runs

    return search_runs.detail(session, context.workspace_id, run_id, threshold=min_similarity)


class RetrievalEvaluationRequest(BaseModel):
    relevant_chunk_ids: list[UUID] = Field(default_factory=list, max_length=200)
    no_answer: bool = False
    k: int = Field(default=5, ge=1, le=20)
    min_similarity: float = Field(default=0.35, ge=-1, le=1)
    rerank_id: UUID | None = None
    category: Literal["精确术语", "中文改写", "无答案", "冲突", "跨段", "追问"] | None = None
    answer_id: UUID | None = None
    citation_support: list[bool] = Field(default_factory=list, max_length=8)


@router.get("/documents/{document_id}/evaluation-chunks")
def evaluation_chunks(
    document_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    from app.services.retrieval_evaluation import active_chunks

    return [
        {"id": str(c.id), "position": c.position, "locator": c.locator, "preview": c.content[:200]}
        for c in active_chunks(session, context.workspace_id, document_id, offset)
    ]


@router.post("/search/runs/{run_id}/evaluation")
def evaluate_search(
    run_id: UUID, body: RetrievalEvaluationRequest, context: WorkspaceDep, session: SessionDep
):
    from app.services.retrieval_evaluation import evaluate

    return commit(
        session,
        lambda: evaluate(
            session,
            context.workspace_id,
            run_id,
            body.relevant_chunk_ids,
            body.no_answer,
            body.k,
            body.min_similarity,
            body.rerank_id,
            category=body.category,
            answer_id=body.answer_id,
            citation_support=body.citation_support,
        ),
    )


class KnowledgeAIRequest(BaseModel):
    request_id: UUID
    mode: Literal["rerank", "answer"]
    min_similarity: float = Field(default=0.35, ge=-1, le=1)
    consent_external_processing: bool = False
    rerank_id: UUID | None = None
    workflow: bool = False


@router.post("/search/runs/{run_id}/ai", status_code=202)
def start_knowledge_ai(
    run_id: UUID, body: KnowledgeAIRequest, context: WorkspaceDep, session: SessionDep
):
    from app.services import knowledge_ai

    return commit(
        session,
        lambda: knowledge_ai.enqueue(
            session,
            context.workspace_id,
            context.user_id,
            run_id,
            body.request_id,
            body.mode,
            body.min_similarity,
            body.consent_external_processing,
            body.rerank_id,
            workflow=body.workflow,
        ),
    )


@router.get("/search/answers")
def answer_history(
    context: WorkspaceDep, session: SessionDep, offset: Annotated[int, Query(ge=0)] = 0
):
    from app.services.knowledge_ai import answer_history

    return answer_history(session, context.workspace_id, context.user_id, offset)


@router.get("/search/answers/{answer_id}/thread")
def answer_thread(
    answer_id: UUID,
    context: WorkspaceDep,
    session: SessionDep,
    offset: Annotated[int, Query(ge=0, le=10000)] = 0,
    limit: Annotated[int, Query(ge=1, le=20)] = 10,
):
    from app.services import knowledge_ai

    return knowledge_ai.answer_thread(
        session, context.workspace_id, context.user_id, answer_id, offset, limit
    )


@router.get("/search/ai/{run_id}")
def knowledge_ai_status(run_id: UUID, context: WorkspaceDep, session: SessionDep):
    from app.services import knowledge_ai

    return knowledge_ai.detail(session, context.workspace_id, run_id, actor_id=context.user_id)


class KnowledgeResumeRequest(BaseModel):
    consent_external_processing: bool = False


@router.post("/search/ai/{run_id}/resume", status_code=202)
def resume_knowledge_ai(
    run_id: UUID, body: KnowledgeResumeRequest, context: WorkspaceDep, session: SessionDep
):
    from app.services import knowledge_ai

    return commit(
        session,
        lambda: knowledge_ai.resume(
            session, context.workspace_id, context.user_id, run_id, body.consent_external_processing
        ),
    )
