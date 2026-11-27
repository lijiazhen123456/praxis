from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

PROMPT_VERSION = "workspace-chat-v1"
SYSTEM_PROMPT = "你是 Praxis 的学习与工程助手。用用户使用的语言回答。对不确定的信息明确说明。"


class Message(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=32000)


class ChatConfig(BaseModel):
    base_url: str | None = Field(default=None, max_length=300)
    model: str | None = Field(default=None, min_length=1, max_length=200)
    api_key: SecretStr | None = Field(default=None, max_length=500)


class ChatRequest(BaseModel):
    request_id: UUID
    allow_external: bool
    messages: list[Message] = Field(min_length=1, max_length=15)
    config: ChatConfig | None = None
    model_profile_id: str | None = Field(default=None, min_length=1, max_length=100)
    group_chat: bool = False
    stream: bool = False
    save_history: bool = True
    mode: Literal["direct", "agent"] = "direct"
    conversation_id: UUID | None = None
    discovery_key: str | None = Field(default=None, max_length=12000)
    category: (
        Literal[
            "exam",
            "english",
            "womens-health",
            "career",
            "recruitment",
            "discovery",
            "knowledge",
            "notes",
            "practice",
            "general",
        ]
        | None
    ) = None

    @model_validator(mode="after")
    def validate_conversation(self):
        if self.model_profile_id and self.config:
            raise ValueError("已保存模型和临时配置只能选择一种")
        if self.group_chat and (not self.model_profile_id or self.mode != "direct"):
            raise ValueError("群聊须使用已保存模型的直接对话")
        roles = ["user" if index % 2 == 0 else "assistant" for index in range(len(self.messages))]
        if roles[-1] != "user" or roles != [message.role for message in self.messages]:
            raise ValueError("对话须由用户发起并以用户消息结束")
        if sum(len(message.content.encode("utf-8")) for message in self.messages) > 128000:
            raise ValueError("对话上下文过长，请开启新对话")
        return self


class ChatReply(BaseModel):
    content: str
    steps: list[dict] = Field(default_factory=list)
    truncated: bool
