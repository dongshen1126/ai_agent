# AI Agent Demo 接口文档

- 版本：v0.1.0
- Base URL：`http://<host>:<port>`（示例用 `http://127.0.0.1:8000`）
- 协议：HTTP + JSON，字符编码 UTF-8
- 在线调试：启动后访问 `/docs`（Swagger UI）或 `/openapi.json`

## 1. 鉴权与用户身份

所有业务接口都要求请求头：

| Header | 必填 | 说明 |
|---|---|---|
| `X-User-Id` | 是 | 用户唯一标识，长度 1~128。**生产环境由网关/登录态注入**，客户端不应自行伪造 |

数据按 `X-User-Id` 隔离：查询、续聊、删除会话时都会校验归属，跨用户访问统一返回 404。

## 2. 公共约定

### 2.1 时间格式

所有时间字段为 SQLite `datetime('now')` 产生的 **UTC** 字符串，格式 `YYYY-MM-DD HH:MM:SS`，例如 `2026-11-28 08:30:00`。

### 2.2 错误响应

FastAPI 标准格式：

```json
{"detail": "会话不存在或已删除"}
```

参数校验失败（422）时 `detail` 为数组：

```json
{"detail": [{"type": "missing", "loc": ["header", "x-user-id"], "msg": "Field required", "input": null}]}
```

### 2.3 状态码

| 状态码 | 含义 |
|---|---|
| 200 | 成功 |
| 404 | 会话不存在 / 已删除 / 不属于当前用户 |
| 422 | 缺少 `X-User-Id` 或请求体校验失败 |
| 429 | 模型服务限流 |
| 502 | 模型服务异常，或模型返回为空 |
| 504 | 模型响应超时 |
| 500 | 服务内部错误 |

模型调用失败（429/502/504）时**本轮问答不会落库**，可直接重试。

---

## 3. 接口列表

### 3.1 健康检查

`GET /health`

无需 `X-User-Id`。用于探活和确认当前模型配置。

**响应 200**

```json
{
  "status": "ok",
  "model": "deepseek-chat",
  "mock_llm": false
}
```

`mock_llm=true` 表示当前为 mock 模式，不会调用真实模型。

---

### 3.2 发送消息（新建 / 续聊）

`POST /v1/chat`

**请求头**

| Header | 必填 | 值 |
|---|---|---|
| `Content-Type` | 是 | `application/json` |
| `X-User-Id` | 是 | 用户 ID |

**请求体**

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `session_id` | string \| null | 否 | 会话 ID。为空/不传则新建会话；传值则在已有会话中继续 |
| `message` | string | 是 | 用户消息，1~8000 字符，不能为纯空白 |

```json
{
  "session_id": null,
  "message": "你好，我叫张三"
}
```

**响应 200**

```json
{
  "session_id": "0f3c2a1e-6b1d-4a5e-9c7f-2d8e4b6a1c33",
  "reply": "你好，张三！有什么可以帮你？"
}
```

**行为说明**

1. `session_id` 为空：新建会话，标题取首条消息前 30 字；
2. `session_id` 有值：校验归属后，取最近 `MAX_HISTORY_MESSAGES` 条历史 + 本次消息发给模型；
3. 成功后同时保存用户消息和助手回复；
4. 模型调用失败时返回 429/502/504，本轮不保存；
5. 续聊时传了不存在/已删除/不属于自己的 `session_id`，返回 404。

**示例**

```bash
# 新建会话
curl -s -X POST http://127.0.0.1:8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-User-Id: u1001" \
  -d '{"message": "你好，我叫张三"}'

# 续聊
curl -s -X POST http://127.0.0.1:8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-User-Id: u1001" \
  -d '{"session_id": "0f3c2a1e-6b1d-4a5e-9c7f-2d8e4b6a1c33", "message": "我叫什么？"}'
```

---

### 3.3 会话列表

`GET /v1/sessions`

按最近更新时间倒序返回当前用户**未删除**的会话，最多 100 条。

**请求头**：`X-User-Id`

**响应 200**

```json
{
  "sessions": [
    {
      "id": "0f3c2a1e-6b1d-4a5e-9c7f-2d8e4b6a1c33",
      "title": "你好，我叫张三",
      "created_at": "2026-11-28 08:30:00",
      "updated_at": "2026-11-28 08:31:12"
    }
  ]
}
```

`title` 可能为 `null`（历史数据）。没有会话时返回 `{"sessions": []}`。

**示例**

```bash
curl -s http://127.0.0.1:8000/v1/sessions -H "X-User-Id: u1001"
```

---

### 3.4 查询会话历史消息

`GET /v1/sessions/{session_id}/messages`

按时间正序返回该会话全部消息（user / assistant）。

**路径参数**

| 参数 | 类型 | 说明 |
|---|---|---|
| `session_id` | string | 会话 ID |

**请求头**：`X-User-Id`

**响应 200**

```json
{
  "session_id": "0f3c2a1e-6b1d-4a5e-9c7f-2d8e4b6a1c33",
  "messages": [
    {
      "id": 1,
      "role": "user",
      "content": "你好，我叫张三",
      "created_at": "2026-11-28 08:30:00"
    },
    {
      "id": 2,
      "role": "assistant",
      "content": "你好，张三！有什么可以帮你？",
      "created_at": "2026-11-28 08:30:02"
    }
  ]
}
```

**错误**

- 404：会话不存在、已删除或不属于当前用户。

**示例**

```bash
curl -s http://127.0.0.1:8000/v1/sessions/0f3c2a1e-6b1d-4a5e-9c7f-2d8e4b6a1c33/messages \
  -H "X-User-Id: u1001"
```

---

### 3.5 删除会话

`DELETE /v1/sessions/{session_id}`

软删除：会话不再出现在列表、不可续聊、历史不可查；消息数据暂时保留在库中（后续可加物理清理任务）。

**请求头**：`X-User-Id`

**响应 200**

```json
{"ok": true}
```

**错误**

- 404：会话不存在、已删除或不属于当前用户（重复删除同样返回 404）。

**示例**

```bash
curl -s -X DELETE http://127.0.0.1:8000/v1/sessions/0f3c2a1e-6b1d-4a5e-9c7f-2d8e4b6a1c33 \
  -H "X-User-Id: u1001"
```

---

## 4. 典型调用流程（App 侧）

1. 用户点「新对话」→ App 生成空状态，首次发消息调 `POST /v1/chat`（不传 `session_id`）；
2. 拿到 `session_id` 和 `reply`，本地保存 `session_id`；
3. 后续每条消息都带同一个 `session_id` 调 `POST /v1/chat`；
4. 「历史会话」页调 `GET /v1/sessions`；
5. 点进某个会话调 `GET /v1/sessions/{id}/messages` 渲染历史；
6. 用户删除对话调 `DELETE /v1/sessions/{id}`。

App 只需持久化 `session_id`，消息历史以服务端为准；也可以在本地缓存消息用于秒开，但刷新时以服务端数据覆盖。

## 5. 配置对接口行为的影响

| 配置项 | 影响 |
|---|---|
| `MAX_HISTORY_MESSAGES` | 每次发给模型的历史消息条数上限（默认 40） |
| `MAX_TOKENS` | 单次回复最大 token（默认 2048） |
| `SYSTEM_PROMPT` | 系统提示词，不出现在消息历史中 |
| `MOCK_LLM` | `true` 时不调真实模型，返回 `[mock] ...` 固定回复 |
| `DEEPSEEK_BASE_URL` / `MODEL` | 模型端点与模型名 |

详见项目根目录 `.env.example`。
