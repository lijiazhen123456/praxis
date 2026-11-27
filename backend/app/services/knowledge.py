import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import delete, func, or_, select

from app.config import get_settings
from app.db import bind_workspace
from app.errors import AppError
from app.models.embedding import ChunkEmbedding, EmbeddingRun
from app.models.v0 import Chunk, Document, DocumentFileVersion, Job
from app.repositories.identity import IdentityRepository
from app.services import document_text
from app.services.common import fail, row, scoped, space_lock
from app.services.identity import IdentityService
from app.services.objects import file_info, object_store
from app.telemetry import JOB_OUTCOMES, job_stage


def ingest(session, workspace_id, title: str, content: bytes, original_filename=None):
    if not content or len(content) > get_settings().max_upload_bytes:
        fail("UPLOAD_SIZE", "文件为空或超过10MB")
    document_text.validate_upload(content, original_filename)
    sha = hashlib.sha256(content).hexdigest()
    return ingest_record(
        session,
        workspace_id,
        title,
        original_filename,
        sha,
        lambda: object_store().put(workspace_id, content)[0],
    )


def ingest_file(session, workspace_id, title, stream, filename, info=None):
    size, sha = validate_file(stream, filename, info)
    return ingest_record(
        session,
        workspace_id,
        title,
        filename,
        sha,
        lambda: object_store().put_file(workspace_id, stream, size),
    )


def validate_file(stream, filename, info=None):
    size, sha = info or file_info(stream)
    if filename.lower().endswith((".pdf", ".doc", ".docx")):
        document_text.validate_upload(stream.read(8), filename)
        stream.seek(0)
    elif size <= 1024 * 1024:
        document_text.validate_upload(stream.read(size), filename)
        stream.seek(0)
    return size, sha


def ingest_record(
    session, workspace_id, title, original_filename, sha, save_object, *, copy_origin=None
):
    space_lock(session, workspace_id)
    existing = session.scalar(
        select(Document).where(
            Document.workspace_id == workspace_id,
            Document.sha256 == sha,
            Document.deleted_at.is_(None),
        )
    )
    if existing:
        # 旧记录没有文件名时，同内容重新上传可补齐原始名称。
        if existing.original_filename is None and original_filename:
            existing.original_filename = original_filename
        return {"document": row(existing), "duplicate": True}
    key = save_object()
    document = Document(
        workspace_id=workspace_id,
        title=title,
        sha256=sha,
        object_key=key,
        status="queued",
        original_filename=original_filename,
        copy_origin=copy_origin,
    )
    session.add(document)
    session.flush()
    job = Job(workspace_id=workspace_id, document_id=document.id, kind="ingest", status="queued")
    session.add(job)
    session.flush()
    return {"document": row(document), "job_id": str(job.id), "duplicate": False}


def copy_document(session, context, document_id, destination_id):
    source_id = context.workspace_id
    if source_id == destination_id:
        fail("COPY_SAME_WORKSPACE", "请选择另一个空间")
    identity = IdentityService(IdentityRepository(session))
    identity.require_workspace(user_id=context.user_id, workspace_id=destination_id)

    # Opposite-direction copies and membership changes take the same workspace locks.
    for workspace_id in sorted((source_id, destination_id)):
        space_lock(session, workspace_id)
        access = identity.require_workspace(user_id=context.user_id, workspace_id=workspace_id)
        if access.role == "viewer":
            fail("WORKSPACE_READ_ONLY", "需要在来源和目标空间都有编辑权限", 403)

    source = scoped(session, Document, source_id, document_id)
    if source.deleted_at or not source.object_key:
        fail("SOURCE_DELETED", "资料正文已删除或不可访问", 404)

    def copy_object():
        store = object_store()
        with store.materialize(source.object_key, source.sha256) as path, path.open("rb") as raw:
            return store.put_file(destination_id, raw, path.stat().st_size)

    bind_workspace(session, destination_id)
    result = ingest_record(
        session,
        destination_id,
        source.title,
        source.original_filename,
        source.sha256,
        copy_object,
        copy_origin={
            "source_workspace_id": str(source_id),
            "source_document_id": str(source.id),
            "source_index_version": source.active_version,
            "source_file_revision": source.file_revision,
            "sha256": source.sha256,
            "actor_id": str(context.user_id),
        },
    )
    bind_workspace(session, source_id)
    return result


def file_versions(document):
    return select(DocumentFileVersion).where(
        DocumentFileVersion.workspace_id == document.workspace_id,
        DocumentFileVersion.document_id == document.id,
    )


def live_document(session, workspace_id, document_id, *, lock=False):
    query = select(Document).where(
        Document.workspace_id == workspace_id, Document.id == document_id
    )
    document = session.scalar(query.with_for_update() if lock else query)
    if document is None or document.deleted_at or not document.object_key:
        fail("SOURCE_DELETED", "资料正文已删除或不可访问", 404)
    return document


def version_conflict(session, document, sha):
    taken = session.scalar(
        select(Document.id).where(
            Document.workspace_id == document.workspace_id,
            Document.id != document.id,
            Document.deleted_at.is_(None),
            Document.sha256 == sha,
        )
    )
    if taken is not None:
        fail("DOCUMENT_HASH_CONFLICT", "空间已有其他资料使用相同原文", 409)


def stage_file(
    session, context, document_id, expected_revision, *, stream=None, filename=None, restore=None
):
    if stream is not None:
        size, sha = validate_file(stream, filename)
    space_lock(session, context.workspace_id)
    current = live_document(session, context.workspace_id, document_id, lock=True)
    versions = file_versions(current)
    if restore is not None:
        target = session.scalar(versions.where(DocumentFileVersion.revision == restore))
        if target is None or target.published_at is None or not target.object_key:
            fail("FILE_VERSION_UNAVAILABLE", "历史原文不可访问", 404)
        sha, filename = target.sha256, target.original_filename
    if sha == current.sha256:
        return {"file_revision": current.file_revision, "job_id": None}
    if current.file_revision != expected_revision:
        fail("FILE_VERSION_CONFLICT", "原文件已更新，请刷新资料后重试", 409)
    job = pending_ingest(session, current.workspace_id, current.id)
    if job is not None:
        existing = (
            session.get(DocumentFileVersion, job.file_version_id) if job.file_version_id else None
        )
        if existing is not None and existing.sha256 == sha:
            return {"file_revision": existing.revision, "job_id": job.id}
        fail("JOB_IN_PROGRESS", "该资料已有解析任务正在排队或运行", 409)
    version_conflict(session, current, sha)
    max_revision = session.scalar(
        versions.with_only_columns(func.max(DocumentFileVersion.revision))
    )
    if max_revision is None:
        session.add(
            DocumentFileVersion(
                workspace_id=current.workspace_id,
                document_id=current.id,
                revision=current.file_revision,
                original_filename=current.original_filename,
                sha256=current.sha256,
                object_key=current.object_key,
                published_at=current.created_at,
            )
        )
        max_revision = current.file_revision
    object_key = (
        target.object_key
        if restore is not None
        else object_store().put_file(current.workspace_id, stream, size)
    )
    candidate = DocumentFileVersion(
        workspace_id=current.workspace_id,
        document_id=current.id,
        revision=max_revision + 1,
        based_on=current.file_revision,
        actor_id=context.user_id,
        original_filename=filename,
        sha256=sha,
        object_key=object_key,
    )
    session.add(candidate)
    session.flush()
    job = Job(
        workspace_id=current.workspace_id,
        document_id=current.id,
        kind="ingest",
        file_version_id=candidate.id,
    )
    session.add(job)
    session.flush()
    return {"file_revision": candidate.revision, "job_id": job.id}


def delete_document(session, workspace_id, document_id):
    space_lock(session, workspace_id)
    document = scoped(session, Document, workspace_id, document_id)
    if document.deleted_at:
        return row(document)
    for run in session.scalars(
        select(EmbeddingRun)
        .where(
            EmbeddingRun.workspace_id == workspace_id,
            EmbeddingRun.document_id == document_id,
        )
        .with_for_update()
    ):
        run.vectors = []
        run.status = "deleted"
    session.execute(
        delete(ChunkEmbedding).where(
            ChunkEmbedding.workspace_id == workspace_id,
            ChunkEmbedding.document_id == document_id,
        )
    )
    document.deleted_at = datetime.now(UTC)
    document.status = "deleting"
    session.add(
        Job(workspace_id=workspace_id, document_id=document.id, kind="delete", status="queued")
    )
    session.flush()
    # 日志独立于DB备份；恢复旧备份后重放，避免已删正文再次可见。
    root = get_settings().object_root.resolve().parent
    root.mkdir(parents=True, exist_ok=True)
    with (root / "deletions.jsonl").open("a", encoding="utf-8") as handle:
        import json

        handle.write(
            json.dumps(
                {
                    "workspace_id": str(workspace_id),
                    "document_id": str(document_id),
                    "deleted_at": document.deleted_at.isoformat(),
                }
            )
            + "\n"
        )
    return row(document)


def pending_ingest(session, workspace_id, document_id):
    return session.scalar(
        select(Job)
        .where(
            Job.workspace_id == workspace_id,
            Job.document_id == document_id,
            Job.kind == "ingest",
            Job.status.in_(("queued", "processing")),
        )
        .limit(1)
    )


def reparse(session, workspace_id, document_id):
    space_lock(session, workspace_id)
    document = scoped(session, Document, workspace_id, document_id)
    if document.deleted_at or not document.object_key:
        fail("SOURCE_DELETED", "原文件不可用，无法重新解析")
    job = pending_ingest(session, workspace_id, document_id)
    if job is None:
        job = Job(
            workspace_id=workspace_id, document_id=document_id, kind="ingest", status="queued"
        )
        session.add(job)
        session.flush()
    return row(job)


def claim(session):
    now = datetime.now(UTC)
    expired = session.scalars(
        select(Job)
        .where(Job.status == "processing", Job.attempts >= 3, Job.lease_until < now)
        .with_for_update(skip_locked=True)
    )
    for exhausted in expired:
        exhausted.status = "failed"
        exhausted.error = "多次中断后已停止，请检查原因并手工重试"
    job = session.scalar(
        select(Job)
        .where(
            Job.attempts < 3,
            or_(Job.status == "queued", (Job.status == "processing") & (Job.lease_until < now)),
        )
        .order_by(Job.created_at)
        .with_for_update(skip_locked=True)
        .limit(1)
    )
    if job is None:
        return None
    job.status = "processing"
    job.attempts += 1
    job.lease_token = uuid4()
    job.lease_until = now + timedelta(seconds=120)
    session.flush()
    return job.id, job.lease_token


def process(session, job_id, token):
    # 锁住租约与document，单事务激活；旧worker不能提交已被接管的任务。
    job = session.scalar(select(Job).where(Job.id == job_id).with_for_update())
    if job is None or job.status != "processing" or job.lease_token != token:
        return False
    document = session.scalar(
        select(Document)
        .where(Document.id == job.document_id, Document.workspace_id == job.workspace_id)
        .with_for_update()
    )
    store = object_store()
    if document.deleted_at or job.kind == "delete":
        session.execute(
            delete(Chunk).where(
                Chunk.workspace_id == job.workspace_id, Chunk.document_id == document.id
            )
        )
        keys = {document.object_key} if document.object_key else set()
        for version in session.scalars(file_versions(document)):
            if version.object_key:
                keys.add(version.object_key)
                version.object_key = None
        for key in keys:
            store.delete(key)
        document.object_key = None
        document.active_version = None
        document.status = "deleted"
    else:
        candidate = (
            session.get(DocumentFileVersion, job.file_version_id) if job.file_version_id else None
        )
        if candidate and (candidate.based_on != document.file_revision or candidate.published_at):
            fail("FILE_VERSION_CONFLICT", "此版本基于旧原件，请从当前版本重新提交", 409)
        source = candidate or document
        if candidate:
            version_conflict(session, document, candidate.sha256)
        word_locations = []
        pdf_locations = []
        filename = (source.original_filename or "").lower()
        with (
            job_stage("documents", "read_and_extract"),
            store.materialize(source.object_key, source.sha256) as raw,
        ):
            if filename.endswith(".docx"):
                content, word_locations = document_text.docx_structure(raw)
            elif filename.endswith(".pdf"):
                content, pdf_locations = document_text.pdf_structure(raw)
            else:
                content = document_text.extract(raw, source.original_filename)
        lines = content.split("\n") if word_locations or pdf_locations else content.splitlines()
        index_version = (document.active_version or 0) + 1
        # Word 优先按章节和表格行分组，其他格式保留按行分块。
        position = 0
        boundaries = (
            document_text.word_boundaries(word_locations)
            if word_locations
            else range(0, len(lines), 30)
        )
        if pdf_locations:
            boundaries = [
                index
                for index, location in enumerate(pdf_locations)
                if (location["page_line"] - 1) % 30 == 0
            ]
        headings, heading_context = document_text.book_structure(lines)
        boundaries = sorted(set(boundaries) | set(headings))
        starts = [*boundaries, len(lines)]
        study_context = {}
        for start, end in zip(starts, starts[1:]):
            study_context = heading_context.get(start, study_context)
            block = "\n".join(lines[start:end])
            if not block.strip():
                continue
            fragments = (
                document_text.word_fragments(block)
                if word_locations
                else (
                    (offset, block[offset : offset + 4000]) for offset in range(0, len(block), 4000)
                )
            )
            for offset, fragment in fragments:
                first_line = start + block.count("\n", 0, offset)
                end_line = first_line + fragment.count("\n") + 1
                session.add(
                    Chunk(
                        workspace_id=job.workspace_id,
                        document_id=document.id,
                        index_version=index_version,
                        position=position,
                        content=fragment,
                        locator={
                            **study_context,
                            "line_start": first_line + 1,
                            "line_end": end_line,
                            "block_offset": offset,
                            "length": len(fragment),
                            **(
                                {
                                    "pdf_lines": pdf_locations[first_line:end_line],
                                    "pdf_page": pdf_locations[first_line]["page"],
                                }
                                if pdf_locations
                                else {}
                            ),
                            **(
                                {"word_lines": word_locations[first_line:end_line]}
                                if word_locations
                                else {}
                            ),
                        },
                    )
                )
                position += 1
        if position == 0:
            fail("EMPTY_DOCUMENT", "资料没有可索引的非空内容")
        document.active_version = index_version
        document.status = "ready"
        if candidate:
            document.file_revision = candidate.revision
            document.original_filename = candidate.original_filename
            document.sha256 = candidate.sha256
            document.object_key = candidate.object_key
            candidate.published_at = datetime.now(UTC)
    job.status = "succeeded"
    job.lease_until = None
    job.error = None
    session.flush()
    return True


def worker_once(factory):
    with job_stage("documents", "claim"), factory.begin() as session:
        # 自动开启事务、自动给你session，离开with 块自动 commit；出错自动 rollback
        acquired = claim(session)
        # 获取一个待处理的任务，如果有的话
    if acquired is None:
        return False
    job_id, token = acquired
    try:
        with job_stage("documents", "process"), factory.begin() as session:
            processed = process(session, job_id, token)
        if processed:
            JOB_OUTCOMES.labels("documents", "ready").inc()
    except Exception as exc:
        with factory.begin() as session:
            job = session.scalar(select(Job).where(Job.id == job_id).with_for_update())
            if job and job.lease_token == token:
                job.status = "failed"
                job.error = (
                    exc.message
                    if isinstance(exc, AppError)
                    else "处理失败，请检查文件完整性、编码或容量后重试"
                )
                document = scoped(session, Document, job.workspace_id, job.document_id)
                if not document.deleted_at and document.active_version is None:
                    document.status = "failed"
        JOB_OUTCOMES.labels("documents", "failed").inc()
    return True


def search(session, workspace_id, query: str, limit: int):
    # autoescape保证%/_按普通关键词处理，不将用户输入视作LIKE模式。
    records = session.execute(
        select(Chunk, Document)
        .join(
            Document,
            (Document.id == Chunk.document_id) & (Document.workspace_id == Chunk.workspace_id),
        )
        .where(
            Chunk.workspace_id == workspace_id,
            Document.deleted_at.is_(None),
            Chunk.index_version == Document.active_version,
            Chunk.content.icontains(query, autoescape=True),
        )
        .order_by(Document.updated_at.desc(), Chunk.position)
        .limit(limit)
    ).all()
    return [
        {
            "chunk_id": str(c.id),
            "document_id": str(d.id),
            "title": d.title,
            "document_version": c.index_version,
            "locator": c.locator,
            "content": c.content,
        }
        for c, d in records
    ]
