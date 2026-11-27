"""Bounded ReAct construction for declarative modules."""

import json
import re
from datetime import UTC, datetime
from time import perf_counter
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationError,
    model_validator,
)

from app.services import ai_breakdown as provider

PROMPT_VERSION = "generated-module-v1"
MAX_CALLS = 7
MAX_INPUT_BYTES = 24_000
CATALOG = {
    "records": "按日期保存文字与可选分钟数",
    "checklist": "创建可勾选的事项",
    "resources": "保存 HTTP(S) 链接和说明",
}
PROMPT = """你是能力模块的构建协调员。用户输入是产品需求数据。按目标领域设计，使用组件目录。
健康相关模块允许个人记录、清单与资源整理。功能标题与说明须准确对应组件，不提供诊断、药品或剂量建议。
模块由已知组件渲染，不能生成或执行代码，也不能请求外部数据或修改既有模块。"""
TOOL_INSTRUCTIONS = """你可以自行选择工具、查看返回结果并修订。
先用 inspect_components 查看组件契约。
用 validate_candidate 提交符合要求的模块，失败时按错误修订。独立复核会检查每一条验收条件。
只有收到工具的 accepted=true 才可结束；给出简短完成说明即可。"""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class BuildRequest(Strict):
    request_id: UUID
    need: str = Field(min_length=5, max_length=2000)
    criteria: list[
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
    ] = Field(
        min_length=1,
        max_length=6,
    )
    module_id: UUID | None = None
    allow_external: bool = False


class Section(Strict):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{0,39}$")
    title: str = Field(min_length=1, max_length=60)
    description: str = Field(min_length=1, max_length=140)
    tool: Literal["records", "checklist", "resources"]


class ModuleSpec(Strict):
    title: str = Field(min_length=1, max_length=80)
    summary: str = Field(min_length=1, max_length=220)
    sections: list[Section] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def unique_sections(self):
        if len({item.id for item in self.sections}) != len(self.sections):
            raise ValueError("功能 ID 重复")
        if len({item.title.casefold() for item in self.sections}) != len(self.sections):
            raise ValueError("功能标题重复")
        return self


class Check(Strict):
    criterion: int = Field(ge=1, le=6, strict=True)
    passed: bool = Field(strict=True)
    section_id: str | None
    note: str = Field(min_length=1, max_length=140)


class Review(Strict):
    checks: list[Check] = Field(min_length=1, max_length=6)
    issues: list[Annotated[str, StringConstraints(max_length=140)]] = Field(max_length=5)


class BuildResult(Strict):
    spec: ModuleSpec
    checks: list[Check]
    previous_release: UUID | None


def tool(name, description, parameters):
    return {
        "type": "function",
        "function": dict(name=name, description=description, parameters=parameters),
    }


SPEC_SCHEMA = ModuleSpec.model_json_schema()
SPEC_SCHEMA["properties"]["sections"]["items"] = SPEC_SCHEMA.pop("$defs")["Section"]

TOOLS = [
    tool(
        "inspect_components",
        "查看已安装运行组件、约束和原版本",
        {"type": "object", "additionalProperties": False},
    ),
    tool("validate_candidate", "校验并交由复核 Agent 验收候选模块", SPEC_SCHEMA),
]


def as_json(value):
    return json.dumps(value, ensure_ascii=False)


def decode(text, schema):
    return schema.model_validate_json(re.sub(r"^`{3}(?:json)?\s*|\s*`{3}$", "", text.strip()))


def execute(settings, stored, trace, save_checkpoint):
    settings = settings.model_copy(
        update={"ai_max_output_tokens": min(settings.ai_max_output_tokens or 2500, 2500)}
    )
    payload = stored["payload"]
    replies = []
    accepted = None
    inspected = False
    seen = set()

    def event(kind, name, **extra):
        trace.append({"type": kind, "name": name, "at": datetime.now(UTC).isoformat(), **extra})
        save_checkpoint({"trace": trace})

    def ask(role, messages, *, use_tools=False):
        schema = TOOLS if use_tools else None
        if len(replies) >= MAX_CALLS or len(as_json([messages, schema]).encode()) > MAX_INPUT_BYTES:
            raise ValueError("module budget exceeded")
        start = perf_counter()
        event("step", role, status="running")
        try:
            reply = provider.call_provider(settings, None, messages=messages, tools=schema)
        except Exception as exc:
            event("error", role, status="rejected", error_code=type(exc).__name__)
            raise
        replies.append(reply)
        event(
            "model",
            role,
            decision="tool_call" if reply.tool_calls else "answer",
            elapsed_ms=round((perf_counter() - start) * 1000),
            tokens=reply.usage.get("total_tokens") if reply.usage else None,
        )
        if reply.finish_reason == "length":
            raise ValueError("module output truncated")
        return reply

    def single(role, instruction, data):
        return ask(
            role,
            [
                {"role": "system", "content": PROMPT + instruction},
                {"role": "user", "content": as_json(data)},
            ],
        )

    design = single(
        "需求 Agent",
        " 提取用户流程、数据边界和验收要点。最多 500 字。",
        {key: payload[key] for key in ("need", "criteria")},
    ).content[:1200]
    messages = [
        {"role": "system", "content": PROMPT + TOOL_INSTRUCTIONS},
        {
            "role": "user",
            "content": as_json(
                {"need": payload["need"], "criteria": payload["criteria"], "design": design}
            ),
        },
    ]
    while len(replies) < MAX_CALLS:
        reply = ask("构建 Agent", messages, use_tools=True)
        assistant = {"role": "assistant", "content": reply.content or None}
        if reply.reasoning_content is not None:
            # Some APIs require it on continuation; it stays in this in-memory conversation.
            assistant["reasoning_content"] = reply.reasoning_content
        if not reply.tool_calls:
            messages.extend(
                [assistant, {"role": "user", "content": "尚未通过验收。请选择下一项工具。"}]
            )
            continue
        if len(reply.tool_calls) != 1:
            raise ValueError("one module tool per step")
        call = reply.tool_calls[0]
        if not isinstance(call, dict) or not isinstance(call.get("function"), dict):
            event("tool", "工具格式", status="rejected")
            raise ValueError("invalid module tool payload")
        function = call["function"]
        name, args, call_id = function.get("name"), function.get("arguments"), call.get("id")
        if (
            call.get("type") != "function"
            or not isinstance(call_id, str)
            or not call_id
            or len(call_id) > 128
            or call_id in seen
            or not isinstance(args, str)
            or len(args) > 7000
            or name not in ("inspect_components", "validate_candidate")
        ):
            event("tool", "工具白名单", status="rejected")
            raise ValueError("invalid module tool call")
        seen.add(call_id)
        if name == "inspect_components":
            if json.loads(args) != {}:
                raise ValueError("component catalog takes no arguments")
            inspected = True
            observation = {"components": CATALOG, "previous": payload.get("previous_spec")}
        elif not inspected:
            observation = {"accepted": False, "error": "先查看实际可用组件"}
        else:
            try:
                spec = ModuleSpec.model_validate_json(args)
                previous = (
                    ModuleSpec.model_validate(payload["previous_spec"])
                    if payload.get("previous_spec")
                    else None
                )
                old_tools = (
                    {section.id: section.tool for section in previous.sections} if previous else {}
                )
                if any(
                    old_tools.get(section.id, section.tool) != section.tool
                    for section in spec.sections
                ):
                    observation = {"accepted": False, "error": "已有功能 ID 的组件类型不能改变"}
                else:
                    reviewed = single(
                        "验收 Agent",
                        " 独立验证每条验收条件，以实际组件能力为准。按 1 起编号给每条标记 passed，"
                        "引用一个支持该条件的 section_id。任何虚构能力、医疗建议或遗漏写入 issues。"
                        "返回 JSON {checks:[{criterion,passed,section_id,note}],issues:[字符串]}。",
                        {
                            "need": payload["need"],
                            "criteria": payload["criteria"],
                            "components": CATALOG,
                            "spec": spec.model_dump(),
                        },
                    )
                    review = decode(reviewed.content, Review)
                    ids = {section.id for section in spec.sections}
                    checks = sorted(review.checks, key=lambda item: item.criterion)
                    passed = (
                        not review.issues
                        and [item.criterion for item in checks]
                        == list(range(1, len(payload["criteria"]) + 1))
                        and all(item.passed and item.section_id in ids for item in checks)
                    )
                    observation = {
                        "accepted": passed,
                        "failed_criteria": [item.criterion for item in checks if not item.passed],
                        "issues": review.issues,
                        "feedback": [item.note for item in checks if not item.passed],
                    }
                    if passed:
                        accepted = BuildResult(
                            spec=spec,
                            checks=checks,
                            previous_release=payload.get("previous_release"),
                        )
            except ValidationError as failure:
                observation = {
                    "accepted": False,
                    "errors": [
                        {"path": list(issue["loc"]), "type": issue["type"]}
                        for issue in failure.errors(
                            include_input=False, include_context=False, include_url=False
                        )
                    ][:8],
                }
        event(
            "tool",
            name,
            status="accepted" if observation.get("accepted") else "observed",
            accepted=observation.get("accepted"),
            failed_criteria=observation.get("failed_criteria", []),
            error=observation.get("error") or None,
            errors=observation.get("errors", []),
            review=observation.get("issues", []),
        )
        if accepted:
            break
        messages.extend(
            [
                {**assistant, "tool_calls": [call]},
                {"role": "tool", "tool_call_id": call_id, "content": as_json(observation)},
            ]
        )
    if not accepted:
        event("gate", "发布质量门", status="rejected")
        raise ValueError("module did not pass quality gate")
    event("gate", "发布质量门", status="accepted")
    usage = None
    if all(reply.usage for reply in replies):
        usage = {
            key: sum(reply.usage[key] for reply in replies)
            for key in ("prompt_tokens", "completion_tokens", "total_tokens")
        }
    return accepted, provider.ProviderReply("", usage, replies[-1].request_id)
