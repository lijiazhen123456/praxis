import hashlib
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import delete, or_, select

from app.config import get_settings
from app.models.embedding import ChunkEmbedding, EmbeddingRun
from app.models.v0 import Chunk, Document, Job
from app.services.common import fail, row, scoped, space_lock
from app.services.objects import LocalObjectStore


def ingest(session, workspace_id, title: str, content: bytes):
    if not content or len(content) > get_settings().max_upload_bytes:
        fail("UPLOAD_SIZE", "文件为空或超过10MB")
    try:
        content.decode("utf-8-sig")
    except UnicodeDecodeError:
        fail("TEXT_ENCODING", "仅支持UTF-8文本，请先转换编码")
    space_lock(session, workspace_id)
    sha = hashlib.sha256(content).hexdigest()
    existing = session.scalar(
        select(Document).where(
            Document.workspace_id == workspace_id,
            Document.sha256 == sha,
            Document.deleted_at.is_(None),
        )
    )
    if existing:
        return {"document": row(existing), "duplicate": True}
    key, sha = LocalObjectStore().put(workspace_id, content)
    document = Document(
        workspace_id=workspace_id, title=title, sha256=sha, object_key=key, status="queued"
    )
    session.add(document)
    session.flush()
    job = Job(workspace_id=workspace_id, document_id=document.id, kind="ingest", status="queued")
    session.add(job)
    session.flush()
    return {"document": row(document), "job_id": str(job.id), "duplicate": False}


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
        return
    document = session.scalar(
        select(Document)
        .where(Document.id == job.document_id, Document.workspace_id == job.workspace_id)
        .with_for_update()
    )
    store = LocalObjectStore()
    if document.deleted_at or job.kind == "delete":
        session.execute(
            delete(Chunk).where(
                Chunk.workspace_id == job.workspace_id, Chunk.document_id == document.id
            )
        )
        if document.object_key:
            store.delete(document.object_key)
        document.object_key = None
        document.active_version = None
        document.status = "deleted"
    else:
        content = store.read(document.object_key, document.sha256).decode("utf-8-sig")
        lines = content.replace("\r\n", "\n").replace("\r", "\n").splitlines()
        index_version = (document.active_version or 0) + 1
        # 固定按行分块，定位可回到原文；超长单行进一步分片并保留列号。
        position = 0
        for start in range(0, len(lines), 30):
            block = "\n".join(lines[start : start + 30])
            if not block.strip():
                continue
            for offset in range(0, len(block), 4000):
                session.add(
                    Chunk(
                        workspace_id=job.workspace_id,
                        document_id=document.id,
                        index_version=index_version,
                        position=position,
                        content=block[offset : offset + 4000],
                        locator={
                            "line_start": start + 1,
                            "line_end": min(start + 30, len(lines)),
                            "block_offset": offset,
                            "length": len(block[offset : offset + 4000]),
                        },
                    )
                )
                position += 1
        if position == 0:
            fail("EMPTY_DOCUMENT", "资料没有可索引的非空内容")
        document.active_version = index_version
        document.status = "ready"
    job.status = "succeeded"
    job.lease_until = None
    job.error = None
    session.flush()


def worker_once(factory):
    with factory.begin() as session:
        # 自动开启事务、自动给你session，离开with 块自动 commit；出错自动 rollback
        acquired = claim(session)
    if acquired is None:
        return False
    job_id, token = acquired
    try:
        with factory.begin() as session:
            process(session, job_id, token)
    except Exception:
        with factory.begin() as session:
            job = session.scalar(select(Job).where(Job.id == job_id).with_for_update())
            if job and job.lease_token == token:
                job.status = "failed"
                job.error = "处理失败，请检查文件完整性、编码或容量后重试"
                document = scoped(session, Document, job.workspace_id, job.document_id)
                if not document.deleted_at and document.active_version is None:
                    document.status = "failed"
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
