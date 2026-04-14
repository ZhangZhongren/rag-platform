# RAG Platform

面向企业与团队场景的 **检索增强生成（RAG）** 平台：支持文档解析、可配置流水线（解析 / 分块 / 嵌入 / 索引 / 检索 / 重排）、向量检索与多轮对话，并提供 Vue 管理后台与 OpenAPI 文档。

> **开源提示**：发布前请在仓库根目录添加 `LICENSE`（如 MIT、Apache-2.0），并替换下文中的许可证说明。默认示例账号与数据库口令仅用于本地开发，**切勿直接用于生产**。

---

## 功能特性

### 用户与权限

- **用户与 JWT**：登录鉴权；支持配置首个管理员自动创建（`AUTH_BOOTSTRAP_*`）。
- **角色**：普通用户与管理员；部分菜单（用户管理、用户反馈等）仅管理员可见。

### 知识库与文档

- **知识库（Knowledge Base）**：创建后为每库维护独立的流水线配置与向量存储。
- **文档库（Document Library）**：文档先进入文档库，经解析得到草稿内容后，可再触发**向量化与索引**写入向量库。
- **入库流水线**：模块化配置，典型阶段包括：
  - **解析（Parser）**：默认 [Docling](https://github.com/DS4SD/docling)（PDF/Office 等）；支持纯文本等适配器。
  - **分块（Chunking）**：如按长度切分，可配置 `chunk_size`、`chunk_overlap`。
  - **嵌入（Embedding）**：如本地 **BGE**、**OpenAI** 兼容接口、哈希占位等。
  - **索引（Indexing）**：**pgvector**（与业务库同 Postgres）或 **Milvus**；管理端可探测向量服务在线状态。
  - **检索（Retrieval）**：向量检索、Top-K、分数阈值、查询改写/压缩等策略（部分依赖 LLM）。
  - **重排（Rerank）**：可配置 provider（如 noop 关闭）。
- **异步任务**：生产环境可通过 **Redis + Celery** 执行入库；开发环境默认在 API 进程内**同步**执行入库，便于本地联调（见下文 `APP_ENV`）。

### 检索与对话

- **检索 API**：对知识库发起向量检索，便于脚本或第三方集成。
- **检索测试**：管理端页面直接调试检索结果。
- **知识查询（RAG 对话）**：基于 [LangGraph](https://github.com/langchain-ai/langgraph) 的对话流，支持绑定知识库、流式回复、引用来源；可对接 **OpenAI 兼容 API** 或 **Ollama** 等。
- **模型与提示词**：模型预设、系统提示词（RAG / 无知识库）可在后台配置。

### 其它

- **图片与 OCR**：对话中图片可由 Docling 抽取文本；可选独立 **PaddleOCR** 服务（`OCR_SERVICE_URL`），与 `docker-compose` 中的 `ocr` 服务配合。
- **健康检查**：概览页展示应用状态与环境。
- **用户反馈**：收集对话侧反馈（管理员查看）。
- **静态资源**：构建后的管理端可挂载在 `/admin`；可选 `web/minimal` 极简 UI 挂载在 `/ui`。

---

## 架构概览

```text
┌─────────────────┐     HTTP      ┌──────────────────┐
│  Vue 管理后台    │ ──────────────► │  FastAPI 后端     │
│  (Vite /admin)  │   /api/v1/*     │  + LangGraph 对话 │
└─────────────────┘                 └─────────┬────────┘
                                            │
              ┌─────────────────────────────┼─────────────────────────────┐
              │                             │                             │
              ▼                             ▼                             ▼
      ┌───────────────┐             ┌───────────────┐             ┌───────────────┐
      │ PostgreSQL    │             │ Redis         │             │ Milvus        │
      │ (+ pgvector)  │             │ (Celery 可选) │             │ (可选向量库)   │
      └───────────────┘             └───────────────┘             └───────────────┘
```

---

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端 | Python 3.11+、[FastAPI](https://fastapi.tiangolo.com/)、SQLAlchemy 2（async）、Alembic、Pydantic |
| 任务 | Celery、Redis |
| 数据库 | PostgreSQL 16（[pgvector](https://github.com/pgvector/pgvector) 镜像） |
| 解析 / 模型 | Docling、PyTorch、Transformers；可选 OpenAI SDK、Ollama、Pymilvus |
| 前端 | Vue 3、TypeScript、Vite、Element Plus、Pinia、Vue Router |

---

## 仓库结构（节选）

```text
rag-platform/
├── backend/                 # FastAPI 应用与 Alembic
│   ├── app/
│   ├── alembic/
│   ├── scripts/             # db_upgrade（迁移）、verify_pgvector、e2e_smoke 等
│   └── pyproject.toml
├── frontend/                # 管理后台源码（构建产物供 /admin）
├── ocr/                     # PaddleOCR 独立服务（Docker 构建）
├── docker-compose.yml       # Postgres、Redis、OCR
├── .env.example             # 环境变量模板
└── README.md
```

---

## 环境准备

- **操作系统**：macOS / Linux / Windows（推荐 WSL2 用于后端与 Docker）。
- **Docker Desktop**（或兼容引擎）：用于启动 Postgres、Redis、OCR。
- **Python 3.11+**：运行后端；建议使用虚拟环境。
- **Node.js 18+**：构建与开发前端。

> 后端依赖包含 **PyTorch、Docling** 等，首次安装体积较大；若仅想体验 API，可仍按文档安装全量依赖。

---

## 数据库初始化

业务数据与 **pgvector** 扩展均通过 **Alembic** 迁移写入目标 PostgreSQL 库（默认 schema 为 `.env` 中的 `POSTGRES_SCHEMA`，一般为 `rag`）。`backend/alembic.ini` 里的 `sqlalchemy.url` 仅为占位符，**真实连接串**由 `backend/alembic/env.py` 在运行时从 `get_settings().postgres.sync_dsn` 注入（即项目根 `.env` 中的 `POSTGRES_*`）。

### 前置条件

1. **PostgreSQL 已可连接**（例如已 `docker compose up -d postgres`），且 `.env` 中 `POSTGRES_HOST`、`POSTGRES_PORT`、`POSTGRES_USER`、`POSTGRES_PASSWORD`、`POSTGRES_DB` 与实例一致。
2. **已安装后端依赖**（下节「安装后端依赖」中的 `pip install .`），否则无法加载 `app` 与 Alembic。
3. 使用**自建 Postgres**（非本仓库 Docker 镜像）时，实例需允许执行 `CREATE EXTENSION vector`（迁移 `20260412_0002_enable_pgvector_extension.py` 会执行该语句）。若无权限，需由 DBA 预先在目标库执行 `CREATE EXTENSION IF NOT EXISTS vector` 后再跑迁移。

### 初始化脚本与命令

| 方式 | 命令 | 说明 |
|------|------|------|
| **推荐：迁移脚本** | `cd backend && python scripts/db_upgrade.py` | 封装 `alembic upgrade head`，可从仓库**任意目录**执行：`python backend/scripts/db_upgrade.py`（脚本会把 `backend` 加入 `sys.path`）。 |
| **Alembic CLI** | `cd backend && alembic upgrade head` | 与上式等价；需在 `backend` 目录下且已安装依赖。 |
| **仅验证 pgvector** | `cd backend && python scripts/verify_pgvector.py` | 在**已完成迁移**的前提下，检查扩展是否存在，并对动态向量表做一次写入/检索探测（不加载 BGE，使用 hash 嵌入）。 |
| **随应用启动** | 启动 `uvicorn` 时 `lifespan` 会调用同一套 `upgrade_database_to_head()` | 与 `db_upgrade.py` **幂等**；CI/生产仍建议单独跑迁移，便于失败重试与发布顺序控制。 |

迁移会依次创建 schema、业务表、启用 **pgvector** 扩展等；首次部署在空库上执行一次即可，之后升级版本时重复执行 `upgrade head` 即可应用到最新 revision。

### 常见问题（数据库）

- **连接被拒绝 / 认证失败**：检查 Postgres 是否监听、`POSTGRES_*` 是否与 Docker 或云实例一致、防火墙与安全组。
- **`permission denied to create extension vector`**：换用带 pgvector 的镜像（如本仓库 `docker-compose`），或在目标库用超级用户预装扩展后再迁移。
- **表已存在 / 版本冲突**：勿对已在用的库随意降级迁移；必要时从备份恢复或使用新的空库。

---

## 快速开始

### 1. 克隆仓库

```bash
git clone <你的仓库地址> rag-platform
cd rag-platform
```

### 2. 启动基础设施（Docker Compose）

在项目根目录：

```bash
docker compose up -d postgres redis
```

- **Postgres**：默认库名/用户与 `.env.example` 中 `POSTGRES_*` 对齐（`law` / `law_kb` 等），端口默认 `5432`。
- **Redis**：默认 `6379`；在 `APP_ENV=production` 且使用 Celery 时需要。

可选：启动 PaddleOCR 服务（图片 OCR 走独立服务时配置 `OCR_SERVICE_URL`）：

```bash
docker compose up -d ocr
```

若拉取 Docker Hub 超时，可参考 `docker-compose.yml` 内注释配置镜像加速器或 `OCR_PYTHON_BASE_IMAGE`。

### 3. 配置环境变量

```bash
cp .env.example .env
```

按环境编辑 `.env`。**至少需要**：

- `POSTGRES_*`：与 Docker 或自建 Postgres 一致。
- `AUTH_BOOTSTRAP_USERNAME` / `AUTH_BOOTSTRAP_PASSWORD`：首次启动且数据库中**没有任何用户**时，自动创建管理员（二选一也可在界面后续创建，但需先有登录途径）。

可选：

- `JWT_SECRET`：生产环境**必须**修改为强随机密钥。
- `OPENAI_API_KEY`、`OPENAI_BASE_URL`、`OPENAI_DEFAULT_MODEL`：使用 OpenAI 或兼容网关时配置。
- `OCR_SERVICE_URL`：例如 `http://127.0.0.1:8890`（本机 OCR 容器映射端口）。
- `APP_ENV`：`dev`（默认）本地入库同步执行；`production` 建议配合 Redis + Celery Worker。


### 4. 安装后端依赖

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -U pip
pip install .
```

### 5. 初始化数据库（迁移）

在已配置项目根 `.env`、且 Postgres 已启动的前提下执行（详见上文 **[数据库初始化](#数据库初始化)**）：

```bash
cd backend
python scripts/db_upgrade.py
```

若在仓库根目录且已激活同一虚拟环境，也可：

```bash
python backend/scripts/db_upgrade.py
```

可选：迁移成功后验证 pgvector 读写：

```bash
cd backend
python scripts/verify_pgvector.py
```

### 6. 启动 API

```bash
cd backend
source .venv/bin/activate   # 若使用 venv
uvicorn app.main:app --reload --host 0.0.0.0 --port 8080
```

启动时仍会（幂等）执行：确认 **schema**、**Alembic upgrade head**、根据 `AUTH_BOOTSTRAP_*` 创建或同步管理员、创建上传目录等。生产环境建议**先**单独跑完 `db_upgrade.py` 再滚动发布进程。

### 7. 安装并启动前端（开发）

另开终端：

```bash
cd frontend
npm install
npm run dev
```

开发服务器默认 **http://127.0.0.1:5173**，并将 `/api` 代理到 **http://127.0.0.1:8080**（见 `frontend/vite.config.ts`）。若后端端口不同，请同步修改代理 `target`。

浏览器访问：**http://127.0.0.1:5173/admin/**（注意 `base` 为 `/admin/`）。

### 8. 生产构建管理端（可选）

```bash
cd frontend
npm run build
```

将 `frontend/dist` 置于仓库预期路径后，由后端挂载在形如 `http://<后端主机>:<端口>/admin/` 的路径下（见 `backend/app/main.py`）。

### 9. API 文档

后端启动后访问：

- Swagger：**http://127.0.0.1:8080/docs**
- ReDoc：**http://127.0.0.1:8080/redoc**

API 前缀默认为 **`/api/v1`**。

---

## 使用指南（推荐流程）

1. **登录**：使用引导创建的管理员账号登录管理后台。
2. **创建知识库**：在「知识库」中新建知识库；检查向量存储状态是否为 `online`（与流水线中 pgvector/Milvus 配置有关）。
3. **配置流水线**：在知识库或配置中心中设置解析、分块、嵌入、索引等参数；嵌入模型如使用本地 BGE，请将模型放到 `LOCAL_EMBEDDING_MODEL_ROOT`（默认 `backend/models`）下与配置一致。
4. **文档库**：上传或登记文档，等待解析完成；在文档详情中确认草稿内容。
5. **建索引**：对已完成解析的文档执行「同步向量」/索引操作（具体按钮以 UI 为准），将向量写入 pgvector 或 Milvus。
6. **检索测试**：在「检索测试」页选择知识库验证召回效果。
7. **知识查询**：在「知识查询」中绑定知识库进行多轮 RAG 对话；可在「模型配置」「系统提示词」中调整行为。

---

## 环境变量参考

以下与 `.env.example` 及 `backend/app/core/config.py` 一致，便于检索（未列出的键以代码为准）。

| 变量 | 说明 |
|------|------|
| `POSTGRES_HOST` / `POSTGRES_PORT` / `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` / `POSTGRES_SCHEMA` | 业务库与 pgvector 默认连接信息 |
| `AUTH_BOOTSTRAP_USERNAME` / `AUTH_BOOTSTRAP_PASSWORD` | 首个管理员自动创建 |
| `AUTH_BOOTSTRAP_SYNC_PASSWORD` | 是否将已存在同名用户密码同步为 `.env` 中密码 |
| `JWT_SECRET` / `JWT_EXPIRE_MINUTES` | JWT 签发 |
| `APP_ENV` | `dev` / `production` 等，影响 Celery 是否默认 eager |
| `CELERY_TASK_ALWAYS_EAGER` | 显式覆盖是否同步执行入库任务 |
| `REDIS_HOST` / `REDIS_PORT` / `REDIS_DB` | Celery broker/backend（见代码中 `_read_value`） |
| `OPENAI_API_KEY` / `OPENAI_BASE_URL` / `OPENAI_DEFAULT_MODEL` | 对话、嵌入、检索改写等 |
| `OCR_SERVICE_URL` | PaddleOCR 服务根 URL |
| `UPLOAD_DIR` | 上传文件目录 |
| `LOCAL_EMBEDDING_MODEL_ROOT` | 本地嵌入模型根目录 |
| `API_PREFIX` | 默认 `/api/v1` |
| `LOG_LEVEL` / `LOG_JSON` | 日志 |

流水线中 **Milvus**、**pgvector 连接覆盖** 等通常在**配置实例 JSON**（各知识库的 pipeline）中填写，而非全部在 `.env`。

---

## 生产环境建议

1. **修改所有默认口令**：Postgres、JWT、引导管理员密码。
2. **设置 `APP_ENV=production`**，并启动 **Redis** 与 **Celery Worker**，避免长任务占用 API 进程。Worker 示例（在项目根或 `backend` 下将 `PYTHONPATH` 指向 `backend`）：

   ```bash
   cd backend
   export PYTHONPATH=.
   celery -A app.tasks.celery_app:celery_app worker -l info
   ```

   队列名以 `CELERY_TASK_DEFAULT_QUEUE` / `CELERY_TASK_INGESTION_QUEUE` 为准（默认 `rag-default`、`rag-ingestion`）；若任务路由有自定义，请以代码为准。

3. **CORS 与反向代理**：生产环境建议用 Nginx 等终止 TLS，并将 `allow_origins` 收紧为实际前端域名（当前代码为开发向的宽松配置）。
4. **资源**：Docling、BGE 等对 CPU/GPU 与内存要求较高，请按并发与文档体量扩容。

---

## 常见问题

**Q：前端报接口 404 或跨域？**  
确认后端已监听与 Vite `proxy.target` 一致的地址端口；生产环境用同源反向代理 `/api` 到后端。

**Q：入库一直 pending 或失败？**  
检查 `APP_ENV` 与 Redis、Worker；查看后端日志与 `ingestion` 相关表。开发环境下默认同步执行，需保证本机依赖与模型路径正确。

**Q：向量库 offline？**  
检查流水线 indexing 配置：pgvector 是否指向可达的 Postgres（含扩展）；Milvus 是否填写 `milvus_host` 等并网络可达。

**Q：对话无回复或报错？**  
检查 `OPENAI_*` 或 Ollama 地址、模型名；确认检索是否返回片段以及系统提示词配置。

---

## 参与贡献

Issues 与 Pull Requests 欢迎。提交前建议：

- 说明复现步骤或需求背景；
- 后端变更尽量附带迁移说明（若涉及 Alembic）；
- 保持与现有代码风格一致。

---

## 许可证

请在仓库根目录自行添加 `LICENSE` 文件并在此处更新说明（例如：**MIT**、**Apache-2.0**）。在选定许可证前，默认保留所有权利；他人使用请征得版权方同意。
