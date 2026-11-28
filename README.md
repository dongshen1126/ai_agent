# AI Agent Demo（Python）

一个**带服务端会话记忆**的最小 AI 对话服务，供手机 App / 现有系统通过 HTTP 接口调用。

- 技术栈：FastAPI + SQLite + OpenAI 兼容协议（默认接 DeepSeek）
- 会话历史保存在服务端，App 只需保存 `session_id`
- 不依赖任何 Agent 框架，核心代码约 300 行，适合 demo / 快速嵌入

## 功能范围

- [x] 单轮 / 多轮对话接口
- [x] 服务端保存会话与全部消息（重启不丢）
- [x] 会话列表、历史查询、删除会话
- [x] 按用户隔离数据（`X-User-Id`）
- [x] mock 模式，无 API Key 也能联调
- [x] 自动裁剪发给模型的历史条数
- [ ] 流式输出（SSE）
- [ ] 工具调用 / function calling
- [ ] 历史摘要、向量检索

## 目录结构

```
ai_agent/
├── app/
│   ├── __init__.py
│   ├── main.py        # FastAPI 入口与路由
│   ├── config.py      # 配置加载（环境变量 / .env）
│   ├── db.py          # SQLite 存取层
│   ├── llm.py         # 模型调用层（换模型只改这里）
│   └── schemas.py     # 请求 / 响应模型
├── sql/
│   └── schema.sql     # 建表语句（服务启动时自动执行）
├── docs/
│   └── API.md         # 接口文档
├── requirements.txt
├── .env.example       # 配置模板
├── .gitignore
├── run.sh             # 启动脚本
└── README.md
```

## 快速开始

### 1. 环境要求

- Python 3.10+（本机 3.14.6 已验证）
- 能访问 DeepSeek API；若走公司内部网关，修改 `DEEPSEEK_BASE_URL` 即可

### 2. 安装依赖

```bash
cd ~/Documents/code/ai_agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3. 配置

```bash
cp .env.example .env
# 编辑 .env，填入 DEEPSEEK_API_KEY
# 如果走内部网关，同时修改 DEEPSEEK_BASE_URL 和 MODEL
```

### 4. 启动

```bash
./run.sh
# 或
python -m app.main
# 开发时可用（改代码自动重载）
uvicorn app.main:app --reload --port 8000
```

默认监听 `0.0.0.0:8000`：

- Swagger 文档：<http://127.0.0.1:8000/docs>
- OpenAPI JSON：<http://127.0.0.1:8000/openapi.json>
- 健康检查：<http://127.0.0.1:8000/health>

### 5. 没有 API Key？用 mock 模式先联调

```bash
MOCK_LLM=true ./run.sh
```

mock 模式下 `POST /v1/chat` 不调用真实模型，直接返回固定回复，会话存储逻辑完全真实。App 侧可以先用这个模式把接口跑通。

> 说明：`.env` 里 `MOCK_LLM=false`，命令行前缀 `MOCK_LLM=true` 优先级更高（python-dotenv 不会覆盖已存在的环境变量）。

## 快速验证

```bash
# 1. 新建会话并对话
curl -s -X POST http://127.0.0.1:8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-User-Id: u1001" \
  -d '{"message": "你好，我叫张三"}'
# => {"session_id":"<UUID>","reply":"..."}

# 2. 带上 session_id 继续对话（服务端自动带上历史）
curl -s -X POST http://127.0.0.1:8000/v1/chat \
  -H "Content-Type: application/json" \
  -H "X-User-Id: u1001" \
  -d '{"session_id": "<UUID>", "message": "我叫什么？"}'

# 3. 会话列表
curl -s http://127.0.0.1:8000/v1/sessions -H "X-User-Id: u1001"

# 4. 历史消息
curl -s http://127.0.0.1:8000/v1/sessions/<UUID>/messages -H "X-User-Id: u1001"

# 5. 删除会话
curl -s -X DELETE http://127.0.0.1:8000/v1/sessions/<UUID> -H "X-User-Id: u1001"
```

完整接口说明见 [docs/API.md](docs/API.md)。

## 设计说明

### 为什么会话历史放在服务端？

1. **模型 Key 只能在服务端**，App 不能直连模型；
2. 每轮对话都要把历史发给模型，历史放服务端可以统一裁剪、审计、删除；
3. 用户换手机 / 重装 App 后上下文不丢；
4. 多端登录时行为一致；
5. 现有系统本来就有用户体系，历史挂在 `user_id` 下最自然。

App 端只需要保存 `session_id`（可再本地缓存一份消息用于快速渲染，但以服务端为准）。

### 会话生命周期

- 一个「对话」= 一个 `session`，`session_id` 为 UUID；
- 服务端**不会主动过期**；只有调用删除接口才标记删除；
- 「删除」为软删除：会话不再可访问，消息行保留（后续可加清理任务）。

### 历史裁剪

每次请求取该会话**最近 `MAX_HISTORY_MESSAGES` 条**消息（默认 40 条，约 20 轮）发给模型，不做摘要。demo 阶段足够，后续可换成「摘要 + 最近 N 条」。

### 数据表

`sql/schema.sql`，两张表：

- `chat_session`：会话（用户、标题、时间、软删除标记）
- `chat_message`：消息（所属会话、角色、内容、时间）

## 嵌入现有系统

两种方式，二选一：

- **方式 A（最省事）**：现有网关加一条路由（如 `/agent/*`）转发到本服务；App 直接调，网关校验现有登录态后注入 `X-User-Id`。
- **方式 B（App 零改动）**：App 只调现有后端，由现有后端转调本服务（内网 HTTP）。适合不想在 App 侧新增域名/证书的场景。

> **安全注意**：服务信任请求头 `X-User-Id`，因此**必须部署在网关之后**，由网关注入并剥离客户端自带的同名头。不要把本服务直接暴露到公网让客户端随意传 `X-User-Id`。

## 部署建议（demo）

- `uvicorn` 单进程、单 worker（SQLite 写入简单可靠）；
- 用 systemd / supervisor / Docker 托管，前置 Nginx 或公司网关做 HTTPS；
- 数据库文件默认 `data/chat.db`，注意挂载持久化目录；
- 日志在 stdout，交给现有日志采集；
- 需要多实例/高并发时，把 SQLite 换成 MySQL（只改 `db.py`）。

## 换模型

模型调用全部在 `app/llm.py`：

- 换 DeepSeek 的模型：只改 `.env` 的 `MODEL`；
- 换内部网关：改 `DEEPSEEK_BASE_URL`（OpenAI 兼容协议即可）；
- 换 Claude 等非 OpenAI 协议：只改 `llm.py` 里 `chat()` 的实现，路由层不用动。

## 已知限制（demo）

- 不做流式输出（需要打字机效果可后续加 SSE）；
- 不做工具调用（后续给 `llm.py` 加 function calling，循环结构不变）；
- 同一会话并发发消息可能交错（demo 未加锁）；
- SQLite 不适合多实例写入；
- `MAX_HISTORY_MESSAGES` 只按条数裁剪，不按 token 精确控制。

## 常见问题

**启动报 `DEEPSEEK_API_KEY 未配置`**
→ 在 `.env` 填 Key；或 `MOCK_LLM=true` 启动。

**接口返回 422**
→ 缺少 `X-User-Id` 请求头，或请求体校验失败（如 message 为空、超过 8000 字）。

**接口返回 404**
→ `session_id` 不存在、已删除，或不属于当前 `X-User-Id`。

**接口返回 502 / 504**
→ 模型服务不可用/超时。本轮问答未落库，可直接重试。

**回复被截断**
→ 调大 `.env` 的 `MAX_TOKENS`。
