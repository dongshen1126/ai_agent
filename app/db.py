"""SQLite 存取层：会话（chat_session）与消息（chat_message）。

所有 SQL 均为参数化查询，避免注入。
"""

import sqlite3
import uuid
from contextlib import contextmanager

from .config import BASE_DIR, settings

SCHEMA_PATH = BASE_DIR / "sql" / "schema.sql"


# ---------------------------------------------------------------------------
# 初始化
# ---------------------------------------------------------------------------
def init_db() -> None:
    """创建数据库文件和表（幂等，可重复执行）。"""
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    schema = SCHEMA_PATH.read_text(encoding="utf-8")
    with _connect() as conn:
        conn.executescript(schema)


def ping() -> None:
    """健康检查用：确认数据库可读。"""
    with _connect() as conn:
        conn.execute("SELECT 1").fetchone()


@contextmanager
def _connect():
    """每次请求独立连接；contextmanager 负责提交 / 回滚 / 关闭。"""
    conn = sqlite3.connect(settings.db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# 会话
# ---------------------------------------------------------------------------
def create_session_with_turn(user_id: str, user_text: str, assistant_text: str) -> str:
    """新建会话并写入第一轮问答，返回 session_id（UUID）。"""
    session_id = str(uuid.uuid4())
    title = _make_title(user_text)
    with _connect() as conn:
        conn.execute(
            "INSERT INTO chat_session (id, user_id, title) VALUES (?, ?, ?)",
            (session_id, user_id, title),
        )
        _insert_message(conn, session_id, "user", user_text)
        _insert_message(conn, session_id, "assistant", assistant_text)
    return session_id


def save_turn(session_id: str, user_text: str, assistant_text: str) -> None:
    """把一轮问答写入已有会话，并刷新会话更新时间。"""
    with _connect() as conn:
        _insert_message(conn, session_id, "user", user_text)
        _insert_message(conn, session_id, "assistant", assistant_text)
        conn.execute(
            "UPDATE chat_session SET updated_at = datetime('now') WHERE id = ?",
            (session_id,),
        )


def get_session(session_id: str, user_id: str) -> sqlite3.Row | None:
    """取未删除且属于该用户的会话；不存在返回 None。"""
    with _connect() as conn:
        return conn.execute(
            "SELECT * FROM chat_session WHERE id = ? AND user_id = ? AND deleted = 0",
            (session_id, user_id),
        ).fetchone()


def list_sessions(user_id: str, limit: int = 100) -> list[sqlite3.Row]:
    """按最近更新时间倒序返回用户未删除的会话。"""
    with _connect() as conn:
        return conn.execute(
            """
            SELECT id, title, created_at, updated_at
            FROM chat_session
            WHERE user_id = ? AND deleted = 0
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()


def soft_delete_session(session_id: str, user_id: str) -> bool:
    """软删除会话（deleted = 1）；返回是否删除成功。"""
    with _connect() as conn:
        cur = conn.execute(
            """
            UPDATE chat_session
            SET deleted = 1, updated_at = datetime('now')
            WHERE id = ? AND user_id = ? AND deleted = 0
            """,
            (session_id, user_id),
        )
        return cur.rowcount > 0


# ---------------------------------------------------------------------------
# 消息
# ---------------------------------------------------------------------------
def get_recent_messages(session_id: str, limit: int) -> list[sqlite3.Row]:
    """按时间正序返回最近 limit 条消息（发给模型的历史）。"""
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT role, content
            FROM chat_message
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_id, limit),
        ).fetchall()
    return list(reversed(rows))


def get_all_messages(session_id: str) -> list[sqlite3.Row]:
    """按时间正序返回会话全部消息（给 App 展示历史）。"""
    with _connect() as conn:
        return conn.execute(
            """
            SELECT id, role, content, created_at
            FROM chat_message
            WHERE session_id = ?
            ORDER BY id
            """,
            (session_id,),
        ).fetchall()


# ---------------------------------------------------------------------------
# 内部工具
# ---------------------------------------------------------------------------
def _insert_message(
    conn: sqlite3.Connection, session_id: str, role: str, content: str
) -> None:
    conn.execute(
        "INSERT INTO chat_message (session_id, role, content) VALUES (?, ?, ?)",
        (session_id, role, content),
    )


def _make_title(text: str, max_len: int = 30) -> str:
    """用首条用户消息生成会话标题。"""
    normalized = " ".join(text.split())
    return normalized[:max_len] + ("…" if len(normalized) > max_len else "")
