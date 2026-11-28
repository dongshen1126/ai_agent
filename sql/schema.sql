-- AI Agent Demo 建表语句（SQLite）
-- 服务启动时会自动执行本文件；也可手动执行：
--   sqlite3 data/chat.db < sql/schema.sql
--
-- 时间字段均为 UTC（SQLite datetime('now')）。

PRAGMA journal_mode = WAL;

-- ---------------------------------------------------------------------------
-- 会话表：一行 = 一个对话
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS chat_session (
    id          TEXT PRIMARY KEY,                 -- UUID
    user_id     TEXT NOT NULL,                    -- 所属用户（来自网关/登录态）
    title       TEXT,                             -- 会话标题（取首条消息前 30 字）
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT NOT NULL DEFAULT (datetime('now')),
    deleted     INTEGER NOT NULL DEFAULT 0        -- 软删除：0 正常，1 已删除
);

CREATE INDEX IF NOT EXISTS idx_chat_session_user
    ON chat_session (user_id, deleted, updated_at DESC);

-- ---------------------------------------------------------------------------
-- 消息表：一行 = 一条消息（user / assistant）
-- ---------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS chat_message (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL REFERENCES chat_session(id) ON DELETE CASCADE,
    role        TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content     TEXT NOT NULL,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_chat_message_session
    ON chat_message (session_id, id);
