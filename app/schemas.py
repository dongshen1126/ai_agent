"""请求 / 响应模型（Pydantic）。"""

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    session_id: str | None = Field(
        default=None, max_length=64, description="会话 ID；为空则自动新建会话"
    )
    message: str = Field(
        ..., min_length=1, max_length=8000, description="用户消息，最长 8000 字符"
    )

    @field_validator("message")
    @classmethod
    def message_not_blank(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("message 不能为空白")
        return value


class ChatResponse(BaseModel):
    session_id: str
    reply: str


class SessionItem(BaseModel):
    id: str
    title: str | None = None
    created_at: str
    updated_at: str


class SessionListResponse(BaseModel):
    sessions: list[SessionItem]


class MessageItem(BaseModel):
    id: int
    role: str
    content: str
    created_at: str


class MessageListResponse(BaseModel):
    session_id: str
    messages: list[MessageItem]


class DeleteResponse(BaseModel):
    ok: bool


class HealthResponse(BaseModel):
    status: str
    model: str
    mock_llm: bool
