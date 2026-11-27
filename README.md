# Praxis · 日迹点（DayTrace）

[English](README.en.md) · [系统架构](docs/system-architecture.md) · [业务设计](docs/business-design.md) · [学习指南](docs/learning-guide.md) · [后续扩展](docs/extension-roadmap.md)

**日迹点是一套可自部署的学习与实践工作台。** 从一份考试教材、一条职位要求或一个英语场景出发，把学习内容变成可执行的任务，把练完的结果变成下一轮学习的依据。

## 系统目标

| 目标 | 系统怎么做 |
| --- | --- |
| 帮初学者找到起点 | 用目标、可用时间和自评明确先学什么，再把计划拆成阶段、知识点和练习。已有资料可以直接开始阅读。 |
| 用练习检验掌握程度 | 考试用错题和模拟查缺补漏，岗位用项目产物和面试演练验证能力，英语用自测和复习识别薄弱主题。 |
| 把每次学习存下来 | 让资料、章节、练习、笔记和选定回答彼此关联，形成按功能及计划可浏览、可搜索、可引用的知识库。 |
| 给新需求留出空间 | 用可审阅、可发布的模块补充工作台，保留执行轨迹、使用记录和版本。 |

**学习闭环**　设定目标 → 能力自评 → 确认计划 → 学习与实践 → 自测或验收 → 复习薄弱点、调整下一轮计划

## 功能亮点与创意点

1. **学习计划能持续丰富知识库。** 比如导入扫描版教材，识别文字后可阅读和检索。按章节归纳考点、练习和记忆卡，选定需要保留的知识或问答归档。更新教材时可查看历史版本，旧回答中失效的引用会标明状态。
2. **不同目标有不同的学习反馈。** 备考围绕考点、错题和限时模拟；岗位成长围绕胜任能力、项目和实践验收；英语按近期薄弱主题调整后续自测，并将错项纳入复习队列。
3. **在资料旁边提问，并把答案留在合适的位置。** 阅读 Markdown 时可选中段落做笔记或打开流式问答。知识库问答可查看引用和追问历史；需要长期保存时，可将选定回答放入个人知识库或当前计划。
4. **Agent 可以构建可用模块。** 把「项目交付日志」写成产品需求，构建过程展示查组件、校验和验收的轨迹。验收通过后可启用填写，模块可以停用，已发布版本可审阅或回滚。
5. **模型按需调用，资料按权限流转。** 已有热点、词卡和历史回答可以继续使用，主动刷新或生成时再使用模型，并可查看用量。空间支持编辑和只读角色，有权限时可复制原文，副本保留独立的解析和版本。

## 主要功能

| 入口 | 功能 |
| --- | --- |
| 今日 | 查看各模块进度及本周安排。按日期填写和查找每日总结，记录学习、锻炼和情绪。按需更新热点与 GitHub 项目。 |
| 考试备战 | 按目标和时间建计划。可仅阅读资料，也能生成和扩展章节考点、脑图、记忆卡与练习。用模拟、复盘及 7 天冲刺 Agent 组织下一步。 |
| 岗位成长 | 随时补充能力方向，将技术知识、案例、项目实作和面试演练放在同一计划，可关联职位要求和成长草稿。 |
| 英语学习 | 按场景学词汇、短语和例句。导入自备音频及字幕，提炼生词并重听。自测按薄弱主题出题，错项进入复习队列。 |
| 健康生活 | 在浏览器中整理选题、资料卡、引用和写作草稿。 |
| 练习与复习、笔记与提问 | 查看待复习项，保存作答、自评、学习笔记和提问。 |
| 知识库 | 按功能和计划浏览资料，检索原文、维护文件版本，复制到有编辑权限的空间。 |
| 智能问答 | 直接提问或基于资料提问，支持流式回答和浏览器语音输入。可把选定回答归入知识库或当前计划。 |
| 招聘岗位与面试 | 更新和筛选公开岗位，收藏或导入岗位原文，并根据职位要求制定成长建议。 |
| 个人设置与空间 | 管理个人资料、模型和用量，创建或切换个人与团队空间，邀请编辑或只读成员。 |

## 扩展功能

在「系统扩展 → 构建知识模块」描述需求，例如「做一个项目实践日志，包含每日记录、验收清单和项目链接」。需求、构建和验收角色依次处理。构建 Agent 在 ReAct 循环中选择组件检查或候选校验工具，根据结果修改候选。界面显示执行步骤、工具结果、验收意见和用量。

验收通过后可预览并确认启用。已发布模块支持升级、回滚、停用、重新启用和删除。当前可运行组件包括日期记录、勾选清单和资源链接。记录按账号和空间保存。应用源码、依赖和容器镜像通过部署流程升级。 [系统架构](docs/system-architecture.md#模型工具和-agent) · [后续扩展](docs/extension-roadmap.md)

## 三个上手示例

| 想做什么 | 从哪里开始 | 一轮结束后可得到什么 |
| --- | --- | --- |
| 准备一场考试 | 进入「考试备战」，创建目标并导入教材或大纲，选一章读考点并完成练习。 | 本章讲义、记忆卡和薄弱点记录，可继续练习或做限时模拟。 |
| 为目标岗位补技能 | 从「招聘岗位与面试」导入岗位原文，或在「岗位成长」直接添加能力，选择一个可交付项目。 | 技能学习计划、知识与练习，以及能用产物或验收标准核对的实践任务。 |
| 把一段听力变成复习材料 | 进入「英语学习」，用自备音频和字幕创建素材，选择生词保存到词卡，再完成一次自测。 | 词汇卡、可重听的素材、逐题结果和待补主题。 |

详细操作、可复现验证和排障见 [项目学习指南](docs/learning-guide.md)。

## DK 词库

从「英语学习 → 记忆卡 → DK 英语词库」按用途、词条形式、原书主题或页码选词。一个词可出现在多个类别，例如 `allergy` 同时出现在餐饮和健康相关类别。

公开源码内置 62 条示范词。可通过「导入词库与原声」载入自己的英文文本版 PDF、TXT 或 JSON。PDF 能读取目录时自动关联书内主题和页码。JSON 支持词条的 `word`、`pages` 和 `categories`。自部署也可以把个人词表放在 `web/src/data/dk-words.local.json` 后重新构建前端。若使用原有纯词列表，应用会根据自动识别的用途和词条形式分组。

## 安装部署与首次启动

准备 Docker Desktop 或 Docker Engine（含 Compose v2）、Python 3.12 和 uv。开发前端时需要 Node.js 22 和 pnpm 9。以下命令从项目根目录的 PowerShell 执行。

### 1. 创建配置

仅在首次安装时复制模板，已有环境沿用现有配置。

```powershell
Copy-Item .env.example .env
Copy-Item backend/.env.example backend/.env
Copy-Item deploy/.env.infrastructure.example deploy/.env.infrastructure
```

| 文件 | 要填写的值 |
| --- | --- |
| `.env` | `POSTGRES_ADMIN_PASSWORD`，数据库管理员密码 |
| `backend/.env` | `MIGRATION_DB_PASSWORD` 与管理员密码一致，另设 `DB_PASSWORD` 供应用使用 |
| `deploy/.env.infrastructure` | `MINIO_ACCESS_KEY`、`MINIO_SECRET_KEY`，用自己的值替换示例 |

原文默认保存到 `backend/var/objects`。需要使用 MinIO 存放原文时，先创建 `MINIO_BUCKET` 对应的桶，再把后端的 `OBJECT_BACKEND` 设为 `minio`，并填写匹配的 MinIO 凭据。已有原文需先迁移和校验。 [存储与部署](docs/system-architecture.md#部署与故障处理)

### 2. 初始化数据库和本机访问

```powershell
docker compose up -d --wait postgres
Push-Location backend
uv sync --locked
uv run alembic upgrade head
uv run python -m scripts.bootstrap_personal --email learner@example.test
uv run python -c "import secrets; print(secrets.token_urlsafe(32))"
Pop-Location
```

将返回的 `user_id` 和生成的令牌分别填入 `backend/.env` 的 `LOCAL_USER_ID` 和 `LOCAL_ACCESS_TOKEN`。已有数据库和个人身份时沿用当前配置。

### 3. 启动和登录

```powershell
Push-Location backend
uv run python -m scripts.prepare_runtime
Pop-Location
$praxisCompose = @(
  '--env-file', '.env',
  '--env-file', 'deploy/.env.runtime',
  '--env-file', 'deploy/.env.infrastructure',
  '-f', 'compose.yaml',
  '-f', 'deploy/compose.v0.yaml',
  '-f', 'compose.infrastructure.yaml',
  '-f', 'compose.celery.yaml'
)
docker compose @praxisCompose up -d --build --wait
docker compose @praxisCompose ps
Invoke-RestMethod http://127.0.0.1:8000/api/health/ready
```

打开网页后，选择「使用本机访问凭据」，或用注册的邮箱和密码登录。脚本初始化的账号使用本机凭据。要测试邮箱注册，可选择另一个邮箱。在「个人设置」填写个人资料和每周可用时间。新开终端执行运维命令时，先重新定义上面的 `$praxisCompose`。 [打开日迹点](http://127.0.0.1:8000)

| 服务 | 本机入口和用途 |
| --- | --- |
| Web / Nginx | `8000`，业务页面和同源 API 代理 |
| FastAPI | `8090`，业务接口与健康检查 |
| PostgreSQL / pgvector | `5432`，账号、计划、索引和向量 |
| Celery Worker、Beat / Redis | Worker 运行后台解析和 AI 作业，Beat 调度，Redis 传递任务和共享缓存。 |
| MinIO | 控制台 `9101`，可选的原文对象存储 |
| Prometheus / Grafana / Jaeger | 分别在 `9090`、`3001`、`16686` 查看指标、仪表盘和请求追踪。 |

### 4. 配置模型（可选）

日常记录、资料导入、关键词检索和内置练习可直接使用。AI 问答、内容生成和模块构建需要聊天模型，向量检索需要单独的 Embedding 模型。

- 在 `backend/.env` 填写 `AI_BASE_URL`、`AI_MODEL`、`AI_API_KEY`。使用供应商兼容接口和实际模型名称。修改环境配置后重新执行启动步骤。
- 如需在网页保存配置，在 `backend` 执行下面的命令，并将值写入 `backend/.env` 的 `MODEL_CONFIG_KEY`。重新启动后在「个人设置 → 模型设置」保存和测试连接。「用量分析」显示请求数、Token 和按配置单价估算的费用。

```powershell
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

- 向量检索使用 `EMBEDDING_BASE_URL`、`EMBEDDING_API_KEY`、`EMBEDDING_MODEL` 和匹配模型输出的 `EMBEDDING_DIMENSIONS`。设置后在知识库选择资料并授权向量化。

## 一般操作

1. **创建计划**。在「考试备战」或「岗位成长」填写目标和时间，完成首次自评，上传资料后按阶段学习、练习及复盘。
2. **导入和阅读**。在计划中导入公开文章或上传资料，也可以在「知识库」上传 TXT、Markdown、PDF、DOCX 或 DOC，单份最多 1 GB。扫描 PDF 由 Worker 尝试中英文 OCR。Markdown 支持章节阅读、摘录、编辑和下载。点击资料行的「版本」更新原文，解析成功后会自动切换。遇到需登录的文章，可使用已授权的浏览器剪藏。
3. **归档和复习**。阅读时选中文字送入问答，可继续追问并把回答归入当前计划或知识库。从「练习与复习」处理错项及到期卡片。
4. **团队协作**。在账户的空间管理创建团队并邀请成员。接收者使用邀请邮箱账号接受。在两个空间都具有编辑权限时，可从资料行复制原文。

## 日常运维

```powershell
docker compose @praxisCompose up -d --wait
docker compose @praxisCompose ps
docker compose @praxisCompose logs --tail 100 api worker beat web
docker compose @praxisCompose stop
```

停止后再次执行第一条即可启动。更新代码前先备份数据库和原文。更新后从根目录执行 `docker compose @praxisCompose up -d --wait postgres`，再到 `backend` 依次运行 `uv sync --locked`、`uv run alembic upgrade head` 和 `uv run python -m scripts.prepare_runtime`，最后在根目录执行 `docker compose @praxisCompose up -d --build --wait`。

备份时保持 PostgreSQL 和使用中的对象存储运行，先停止 Web、API、Worker 和 Beat，并退出本地开发进程。然后在 `backend` 运行下面的命令。每次使用一个新目录。

```powershell
uv run python -m scripts.backup create var/backups/first-backup --maintenance-confirmed
uv run python -m scripts.backup verify var/backups/first-backup
```

`.env` 文件和私有资料留在本机。保存好配置密钥，恢复时仍需使用。 [备份和恢复步骤](docs/learning-guide.md#备份与恢复演练)

| 情况 | 从哪里检查 |
| --- | --- |
| 网页打不开或登录失败 | 查 Web 和 API 的状态及 `/api/health/ready`，再核对数据库迁移和本机凭据。 |
| 资料持续排队 | 查看「处理状态」，核对 Worker、Beat 和 Redis 的状态与日志。 |
| 模型报错 | 在个人设置测试连接，核对接口地址、模型名称、用量限制和 Embedding 配置。 |

## 开发与验证

- 前端在 `web` 执行 `pnpm install --frozen-lockfile`、`pnpm typecheck`、`pnpm build`。开发服务通过 Umi 将 `/api` 转发到本机 8090。
- 后端在 `backend` 执行 `uv sync --locked`。回归测试需要独立 PostgreSQL。 [测试库与运行方法](docs/learning-guide.md#测试与回归)
- 已有功能与待验收项分别记录在业务设计及扩展路线。 [业务设计](docs/business-design.md) · [当前项目待办](docs/extension-roadmap.md#当前项目待办)
