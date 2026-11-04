import logging
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.errors import AppError

logger = logging.getLogger("praxis.http")


class FieldError(BaseModel):
    field: str
    code: str
    message: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    fields: list[FieldError] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    error: ErrorDetail
    request_id: str


def error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    fields: list[FieldError] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(
        error=ErrorDetail(
            code=code,
            message=message,
            fields=fields or [],
        ),
        request_id=request.state.request_id,
    )

    return JSONResponse(
        status_code=status_code,
        content=body.model_dump(mode="json"),
        headers=headers,
    )


def install_http_errors(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_tracking(request: Request, call_next):
        # 由服务端生成，不直接信任客户端传入的编号。
        request.state.request_id = uuid4().hex

        try:
            response = await call_next(request)
        except Exception as exc:
            # 不记录异常全文、请求正文、查询参数或凭据。
            logger.error(
                "request_id=%s unhandled_type=%s",
                request.state.request_id,
                type(exc).__name__,
            )
            response = error_response(
                request,
                status_code=500,
                code="INTERNAL_ERROR",
                message="服务暂时异常，请稍后重试",
            )

        response.headers["X-Request-ID"] = request.state.request_id

        logger.info(
            "request_id=%s method=%s status=%s",
            request.state.request_id,
            request.method,
            response.status_code,
        )
        return response

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError):
        return error_response(
            request,
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(
        request: Request,
        exc: StarletteHTTPException,
    ):
        codes = {
            401: "UNAUTHORIZED",
            403: "FORBIDDEN",
            404: "NOT_FOUND",
            409: "CONFLICT",
            503: "SERVICE_UNAVAILABLE",
        }

        return error_response(
            request,
            status_code=exc.status_code,
            code=codes.get(exc.status_code, "HTTP_ERROR"),
            message=(exc.detail if isinstance(exc.detail, str) else "请求处理失败"),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        request: Request,
        exc: RequestValidationError,
    ):
        fields = [
            FieldError(
                field=".".join(str(part) for part in error["loc"]),
                code=error["type"],
                message="字段缺失、格式错误或不符合约束",
            )
            for error in exc.errors()
        ]

        return error_response(
            request,
            status_code=422,
            code="VALIDATION_ERROR",
            message="请求参数校验失败",
            fields=fields,
        )

    @app.exception_handler(SQLAlchemyError)
    async def handle_database_error(
        request: Request,
        exc: SQLAlchemyError,
    ):
        logger.error(
            "request_id=%s database_error_type=%s",
            request.state.request_id,
            type(exc).__name__,
        )

        return error_response(
            request,
            status_code=503,
            code="DATABASE_UNAVAILABLE",
            message="数据库操作暂不可用",
        )
