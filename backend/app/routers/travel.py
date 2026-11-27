from fastapi import APIRouter, Query, UploadFile
from sqlalchemy import select

from app.dependencies import SessionDep, WorkspaceDep
from app.models.ai import AIRun
from app.routers.planning import commit
from app.services import travel_learning as service
from app.services.common import fail
from app.services.dk_words import extract_dk_entries

router = APIRouter(prefix="/v1/workspaces/{workspace_id}/travel", tags=["travel"])


@router.post("/dk-vocabulary/import")
def import_dk_vocabulary(file: UploadFile, context: WorkspaceDep):
    if not (file.filename or "").lower().endswith(".pdf"):
        fail("DK_PDF_REQUIRED", "请选择带文本层的英文版 DK PDF", 422)
    if file.size is None or file.size > 80 * 1024**2:
        fail("DK_PDF_TOO_LARGE", "DK PDF 不能超过 80 MB", 413)
    try:
        entries = extract_dk_entries(file.file)
    except Exception:
        fail("DK_PDF_INVALID", "无法解析 PDF，请检查文件是否完整且未加密", 422)
    if not entries:
        fail("DK_INDEX_NOT_FOUND", "没有读到词目索引，请选英文文本版 PDF 或导入 TXT/JSON 词表", 422)
    return {"words": [item["word"] for item in entries], "entries": entries}


@router.get("/state")
def state(context: WorkspaceDep, session: SessionDep):
    return service.public(service.record(session, context))


@router.post("/source")
def source(body: service.LinkSource, context: WorkspaceDep):
    return service.extract_source(body.url)


@router.put("/state")
def save(body: service.Save, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.save(session, context, body))


@router.get("/quiz-results")
def quiz_results(context: WorkspaceDep, session: SessionDep):
    return service.quiz_history(session, context)


@router.post("/quiz-results")
def save_quiz_result(body: service.QuizAttempt, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.save_quiz_attempt(session, context, body))


@router.get("/dk-progress")
def dk_progress(context: WorkspaceDep, session: SessionDep):
    row = service.record(session, context)
    return row.state.get("_dk_cursor") if row else None


@router.put("/dk-progress")
def save_dk_progress(body: service.VocabularyCursor, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.save_cursor(session, context, body))


@router.post("/study-ai/history")
def study_history(body: service.StudyLookup, context: WorkspaceDep, session: SessionDep):
    return service.find_study_run(session, context, body)


@router.post("/study-ai", status_code=202)
def study_ai(body: service.StudyAI, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.study_ai(session, context, body))


@router.get("/weekly")
async def weekly(context: WorkspaceDep):
    return await service.weekly()


@router.post("/weekly/refresh")
async def refresh(context: WorkspaceDep, backfill: bool = False):
    return await service.refresh_weekly(backfill)


@router.post("/expressions", status_code=202)
def correct(body: service.Correct, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: service.correction(session, context, body))


@router.get("/expressions")
def expressions(context: WorkspaceDep, session: SessionDep, scene: str = Query(max_length=100)):
    return [
        service.public_run(run)
        for run in session.scalars(
            select(AIRun)
            .where(
                AIRun.workspace_id == context.workspace_id,
                AIRun.actor_id == context.user_id,
                AIRun.prompt_version == service.PROMPT_VERSION,
                AIRun.input["payload"]["scene"].as_string() == scene,
            )
            .order_by(AIRun.created_at.desc())
            .limit(5)
        )
    ]
