"""AI Agent Demo 服务入口。

启动方式：
    python -m app.main
或：
    uvicorn app.main:app --host 0.0.0.0 --port 8000

接口文档：
    Swagger UI: http://<host>:<port>/docs
    OpenAPI:    http://<host>:<port>/openapi.json
"""

import logging
import time
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Request

from . import db, llm
from .config import settings
from .schemas import (
    ChatRequest,
    ChatResponse,
    DeleteResponse,
    HealthResponse,
    MessageItem,
    MessageListResponse,
    SessionItem,
    SessionListResponse,
)

logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)
logger = logging.getLogger("ai_agent")

# 用户身份统一从请求头取（生产环境应由网关/登录态注入，禁止客户端伪造）
UserId = Annotated[
    str,
    Header(
        alias="X-User-Id",
        min_length=1,
        max_length=128,
        description="用户 ID，由网关或现有登录态注入",
    ),
]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    db.init_db()
    llm.ensure_configured()
    logger.info(
        "服务启动 model=%s mock=%s db=%s",
        settings.model,
        settings.mock_llm,
        settings.db_path,
    )
    yield


app = FastAPI(
    title="AI Agent Demo API",
    description="带服务端会话记忆的 AI 对话服务（默认接 DeepSeek，OpenAI 兼容协议）",
    version="0.1.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def access_log(request: Request, call_next):
    """访问日志：只记录方法、路径、状态码和耗时，不记录消息内容。"""
    start = time.perf_counter()
    response = await call_next(request)
    cost_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "%s %s -> %s %.1fms",
        request.method,
        request.url.path,
        response.status_code,
        cost_ms,
    )
    return response


# ---------------------------------------------------------------------------
# 健康检查
# ---------------------------------------------------------------------------
@app.get("/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    """探活接口：确认服务与数据库可用。"""
    db.ping()
    return HealthResponse(
        status="ok", model=settings.model, mock_llm=settings.mock_llm
    )


# ---------------------------------------------------------------------------
# 对话
# ---------------------------------------------------------------------------
@app.post("/v1/chat", response_model=ChatResponse, tags=["chat"])
def chat(req: ChatRequest, user_id: UserId) -> ChatResponse:
    """发送一条消息。

    - `session_id` 为空：新建会话，返回新的 `session_id`
    - `session_id` 有值：在该会话上下文中继续对话
    - 服务端自动保存本轮问答；模型调用失败时不落库，可直接重试
    """
    session_id = req.session_id
    if session_id:
        if db.get_session(session_id, user_id) is None:
            raise HTTPException(status_code=404, detail="会话不存在或已删除")
        history = db.get_recent_messages(session_id, settings.max_history_messages)
    else:
        history = []

    messages: list[dict[str, str]] = [
        {"role": "system", "content": settings.system_prompt}
    ]
    messages.extend(
        {"role": row["role"], "content": row["content"]} for row in history
    )
    messages.append({"role": "user", "content": req.message})

    try:
        reply = llm.chat(messages)
    except llm.LLMRateLimitError:
        raise HTTPException(status_code=429, detail="模型请求过于频繁，请稍后重试")
    except llm.LLMTimeoutError:
        raise HTTPException(status_code=504, detail="模型响应超时，请稍后重试")
    except llm.LLMError:
        logger.exception("模型调用失败")
        raise HTTPException(status_code=502, detail="模型服务暂时不可用，请稍后重试")

    if not reply:
        raise HTTPException(status_code=502, detail="模型返回为空，请稍后重试")

    if session_id:
        db.save_turn(session_id, req.message, reply)
    else:
        session_id = db.create_session_with_turn(user_id, req.message, reply)

    return ChatResponse(session_id=session_id, reply=reply)


# ---------------------------------------------------------------------------
# 会话管理
# ---------------------------------------------------------------------------
@app.get("/v1/sessions", response_model=SessionListResponse, tags=["session"])
def list_sessions(user_id: UserId) -> SessionListResponse:
    """查询当前用户的会话列表（按最近更新时间倒序，最多 100 条）。"""
    rows = db.list_sessions(user_id)
    return SessionListResponse(
        sessions=[SessionItem(**dict(row)) for row in rows]
    )


@app.get(
    "/v1/sessions/{session_id}/messages",
    response_model=MessageListResponse,
    tags=["session"],
)
def get_messages(session_id: str, user_id: UserId) -> MessageListResponse:
    """查询某会话的全部历史消息（按时间正序）。"""
    if db.get_session(session_id, user_id) is None:
        raise HTTPException(status_code=404, detail="会话不存在或已删除")
    rows = db.get_all_messages(session_id)
    return MessageListResponse(
        session_id=session_id,
        messages=[MessageItem(**dict(row)) for row in rows],
    )


@app.delete(
    "/v1/sessions/{session_id}", response_model=DeleteResponse, tags=["session"]
)
def delete_session(session_id: str, user_id: UserId) -> DeleteResponse:
    """删除会话（软删除，删除后不可再访问）。"""
    if not db.soft_delete_session(session_id, user_id):
        raise HTTPException(status_code=404, detail="会话不存在或已删除")
    return DeleteResponse(ok=True)


# ---------------------------------------------------------------------------
# 本地直接运行：python -m app.main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port)
