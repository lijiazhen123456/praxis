import csv
import io
import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, File, Form, UploadFile
from pydantic import ValidationError
from sqlalchemy import select

from app.dependencies import SessionDep, WorkspaceDep
from app.models.v0 import Evaluation, Review
from app.routers.planning import commit
from app.schemas.reviews import EvaluationInput, ReviewConfirm, ReviewDraft
from app.services import reviews
from app.services.common import fail, row

router = APIRouter(prefix="/v1/workspaces/{workspace_id}", tags=["reviews"])


@router.get("/reviews")
def listing(context: WorkspaceDep, session: SessionDep):
    return [
        row(r)
        for r in session.scalars(
            select(Review)
            .where(Review.workspace_id == context.workspace_id)
            .order_by(Review.week_start.desc(), Review.revision.desc())
        )
    ]


@router.post("/reviews/draft")
def draft(data: ReviewDraft, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: reviews.review_draft(session, context.workspace_id, data))


@router.post("/reviews/{review_id}/confirm")
def confirm(review_id: UUID, data: ReviewConfirm, context: WorkspaceDep, session: SessionDep):
    return commit(
        session, lambda: reviews.confirm_review(session, context.workspace_id, review_id, data)
    )


@router.get("/evaluations")
def evaluations(context: WorkspaceDep, session: SessionDep):
    return [
        row(e)
        for e in session.scalars(
            select(Evaluation)
            .where(Evaluation.workspace_id == context.workspace_id)
            .order_by(Evaluation.created_at.desc())
        )
    ]


@router.post("/evaluations")
def evaluation(data: EvaluationInput, context: WorkspaceDep, session: SessionDep):
    return commit(session, lambda: reviews.evaluate(session, context.workspace_id, data))


@router.post("/evaluations/import")
def import_cases(
    context: WorkspaceDep,
    session: SessionDep,
    file: Annotated[UploadFile, File()],
    title: Annotated[str, Form(min_length=1, max_length=100)],
    dataset_version: Annotated[str, Form(min_length=1, max_length=100)],
):
    content = file.file.read(1024 * 1024 + 1)
    if len(content) > 1024 * 1024:
        fail("EVALUATION_TOO_LARGE", "用例文件不能超过1MB")
    try:
        content = content.decode("utf-8-sig")
        if (file.filename or "").lower().endswith(".csv"):
            cases = list(csv.DictReader(io.StringIO(content)))
        else:
            cases = json.loads(content)
        data = EvaluationInput(title=title, dataset_version=dataset_version, cases=cases)
    except (UnicodeDecodeError, ValueError, TypeError, ValidationError):
        fail("EVALUATION_FORMAT", "用例格式错误，请按JSON数组或CSV字段模板导入")
    return commit(session, lambda: reviews.evaluate(session, context.workspace_id, data))
