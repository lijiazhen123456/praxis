个人成长 AI 系统技术设计

框架选型  整体设计  详细设计  开发步骤

技术基线  Python  TypeScript  PostgreSQL
版本  技术设计 1.0
日期  2026 年 10 月 27 日
对应需求  功能需求书 V2 开发实施版

### 实施结论

建议采用 FastAPI + SQLAlchemy + Alembic + PostgreSQL/pgvector，前端采用 React + TypeScript + Umi + Ant Design。V0 先完成确定性业务闭环；V1 用 LangGraph 承载 AI 状态流程与人工确认，AgentScope 作为后续对照适配器。知识处理流程、来源引用、worker 和模型适配方式参考 RAGFlow，业务领域与数据模型独立设计。

### 适用约束

单人开发，具有后端基础，每周投入 10–20 小时，个人笔记本 Docker，无独显要求。先持续自用，验证后邀请 5–20 人试用。项目本身就是 FDE 实践：需求、取舍、实现、评估、发布、故障和用户反馈均沉淀成技能证据。

| 已确定 | 本次设计决策 |
| --- | --- |
| 语言与数据库 | Python、TypeScript、PostgreSQL 为固定约束；不采用 MySQL |
| 知识存储 | 首选 PostgreSQL 全文检索与 pgvector；附件抽象为本地文件或 MinIO |
| 代理框架 | LangGraph 为默认实施方案；AgentScope 做受控对比，正式运行只维护一个 |
| 部署形态 | 模块化单体 API + 独立 worker；Docker Compose；从轻量档起步 |
| 文档定位 | 可用于建立仓库、设计表与接口、拆开发任务；示例不是已运行的应用代码 |

所有工时、资源、性能和对比指标是初始设计目标，需通过原型校准。框架信息与招聘资料核查日期为 2026 年 10 月 27 日；公开岗位样本不代表全市场统计。

## 阅读导航与设计关系

| 章节 | 用途 |
| --- | --- |
| 01–04 选型依据 | 官方更新、岗位样本、框架比较、最终技术栈 |
| 05–08 整体架构 | 组件关系、代码目录、领域边界、部署与依赖 |
| 09–13 数据设计 | 表清单、关键 DDL、隔离、状态与事务、备份迁移 |
| 14–18 核心功能详细设计 | 计划、执行、证据、知识管道、检索与问答 |
| 19–23 AI 与异步执行 | 状态图、确认恢复、框架边界、worker、成本 |
| 24–27 前端与接口 | 页面组件、类型、接口、安全和可观测性 |
| 28–31 开发与验收 | 阶段步骤、首批任务、测试门禁、FDE 作品证据 |
| 32 参考来源 | 官方仓库文档与企业直接发布的岗位链接 |

### 与功能需求书的关系

功能需求书 V2 定义用户故事、业务规则和验收；本文解释如何实现。F01–F22、C01–C16 和 E2E01–10 沿用原编号。Python、TypeScript、PostgreSQL 优先于任何参考项目默认选型；本文以 FastAPI 替换先前讨论中的 Flask 建议，并说明原因。

### 版本范围

V0 为 8 个有效投入周的自用基础版，可不配置模型；V1 在第 9–24 周逐步实现 AI、检索评估、工具与交付演练；V2 为后续邀请试用版，另行预算。健康生活模块预留领域接口，不在核心开发路径。

### 阅读顺序

先读第 04、05、09、19、28 章确定边界，再执行第 29 章的首批任务。遇到实现分歧时查看对应领域详细设计，不通过直接修改代理提示绕过业务规则。

## 01 最新官方信息与实际影响

| 来源与事实 | 对本项目的影响 |
| --- | --- |
| AgentScope 官方发布页显示 2.0 系列，核查时最新项为 v2.0.11；README 包含 2026 年 9–10 月更新 [S1 S2] | 纳入正式候选，不能仅按早期多代理演示框架评价；具体依赖仍须锁定验证 |
| 官方 SOP 文档描述顺序里程碑、验证与可保存状态，同时明确 experimental；latest 链接指向开发版 [S3] | 适合后续实验；核心计划和技能评级采用独立业务规则，不依赖实验接口 |
| AgentScope Agent Service 提供托管能力；所读开发版文档明确默认身份占位需替换，分布式部分标 WIP [S4] | 接入框架不能省掉本系统账号、权限和数据库隔离验收 |
| LangGraph 官方文档提供 checkpoint、store 和 interrupt/resume [S5 S6] | 与计划建议、人工采纳、进程恢复的需求匹配；仍需自行做副作用幂等 |
| RAGFlow v0.22.0 的 Python 与前端清单可作为明确标签参考 [S7 S8] | 借鉴模块组织和交互；不追随 main 分支持续变动，不全量复制依赖 |

### 信息使用原则

文档中的选型结论是针对本项目约束的工程判断，不是框架性能排名。发布记录、README 和开发版文档分别标识；没有运行对比实验，不宣称某框架更快、更便宜或生产稳定性更高。

### 暂不进入主线的热点

实时语音、通用浏览器代理、自动安装工具、复杂多代理团队、知识图谱和全自动编码不进入首版。这些能力只有在真实反馈提出问题、且新增评估证明收益后才排期。MCP 先学会受控接入和权限边界，不把协议本身当产品价值。

## 02 招聘样本与能力选择

使用 4 个企业直接发布的岗位页面作定性样本，覆盖国内企业应用与海外 FDE。样本按与本项目的相关性选取，并非随机抽样；职位是否继续招聘和所在地区要求需在投递前重新核实。

| 企业与岗位 | 从岗位中抽取的重点 | 对应项目证据 |
| --- | --- | --- |
| Redapt Agentic AI FDE [S9] | Python/TypeScript、代理模式、客户交付；框架经验为加分 | 全栈服务、成本与安全报告、演示材料 |
| gravity9 AI FDE [S10] | Python 工程、检索、状态恢复、人工介入、至少一种编排框架 | 冻结评估集、恢复测试、框架对比 ADR |
| FabriXAI FDE [S11] | 后端和前端、API 鉴权、云与数据集成、客户沟通 | 邀请用户试用、权限测试、接入与交接手册 |
| decact 企业 Agent 开发 [S12] | Python/Java、SQL、系统集成、业务理解；LangGraph/FastAPI 等为加分 | 业务对象模型、工具契约、需求到发布追踪 |

### 可支持的结论

这些样本支持将工程交付、RAG、评估、权限、可观测性和客户沟通列为学习主线。LangGraph 在部分样本中被明确列举；样本未明确要求 AgentScope 不能推出其缺乏市场需求，也不能据此计算框架市场份额。

### 对学习计划的调整

保留 SQL、异步 Python、类型、测试、Docker、恢复和问题澄清；只选一个主编排框架学深，再通过同一业务流程验证另一个框架的可迁移性。金融科技经验体现在资料版本、证据、审批边界和风险解释，不通过增加复杂代理数量体现。

### 市场验证机制

每两个月人工更新一次 5–10 条目标岗位记录，保存地区、职级、链接、技能原文和日期，再调整候选学习任务。该功能可作为后续生活化信息模块，不自动爬取招聘平台，也不把关键词出现次数直接转为掌握优先级。

## 03 框架比较与决策记录

| 候选 | 适合承担的职责 | 本项目取舍 |
| --- | --- | --- |
| LangGraph | 显式状态图、checkpoint、人工中断恢复 [S5 S6] | 默认主框架；流程边界与业务状态容易一一对应 |
| AgentScope | 代理与服务化候选；SOP 与团队流程需按锁定版验证 [S1–S4] | 保留比较适配器；若真实任务与生态匹配，可替换主框架 |
| RAGFlow | 知识处理、检索调试与产品交互参考 [S7 S8 S13] | 作为参考产品，不作为整个成长系统的业务底座 |
| 直接 SDK 与规则 | 短流程、结构输出、确定性校验 | V0 默认，V1 简单任务继续使用；不强制所有请求经过代理 |

### ADR001 主框架选择

约束：单人维护、PostgreSQL、明确的人机确认、恢复与审计需求。决策：V1 采用 LangGraph，数据库业务状态为权威，框架只组织 AI 步骤。原因是其公开能力与本项目的状态流程直接匹配，并具有样本岗位中的可迁移学习价值。此为设计判断，尚无本地基准结果。

### 何时改用 AgentScope

若目标岗位或合作团队以 AgentScope 为主，或对照原型显示其服务集成显著减少维护工作，可在 V1 正式接入前调整。比较必须覆盖模型一致、输入一致、恢复、确认、成本、权限和升级工作量。不能仅凭演示界面或下载量切换。

### 限定对比实验

V1 初始安排最多 8 小时，对同一“检索资料 → 建议任务 → 用户确认”流程实现最小两套适配器。20 个正常输入与 10 个失败/恢复场景逐例核验；记录开发耗时、依赖数、通过数、模型调用、令牌、p95 延迟与调试过程。安全/恢复任一关键失败均不放行；无明显收益则维持默认，停止继续双栈投入。

## 04 最终技术栈与版本策略

| 层次 | 推荐方案 | 选择理由与阶段 |
| --- | --- | --- |
| 语言与依赖 | Python 3.12、uv；TypeScript 5、pnpm | 建议兼容基线，非最新版本声明；建仓时锁补丁版本 |
| API | FastAPI、Pydantic 2、Uvicorn | 类型化契约、异步外部调用；有意区别于 RAGFlow 标签中的 Flask |
| 数据库 | PostgreSQL 17、pgvector；SQLAlchemy 2、Alembic、psycopg 3 | 业务、JSONB、全文和向量集中管理；数据库固定为 PostgreSQL |
| 前端 | React 18、Umi 4、Ant Design 5、TanStack Query 5、Zustand | 参考 RAGFlow 标签选型 [S8]；不复制全部依赖 |
| AI | LangGraph、PostgreSQL checkpointer；模型 ProviderAdapter | 按验证结果锁定兼容版；AgentScope 仅实验 extras |
| 文件 | LocalObjectStore → MinIO S3 接口 | V0 本地受控目录；V1 按需求启用 MinIO |
| 异步 | PostgreSQL Job + worker；Valkey 可选通知/缓存 | 首版数据库队列，避免两个权威状态源 |
| 交付 | Docker Compose、Nginx、pytest、Playwright、Ruff、tsc | 复现、测试与同源代理；部署不引入 Kubernetes |

### 为何不照搬所有 RAGFlow 依赖

RAGFlow 标签基础部署包含多个存储服务可选项 [S13]。本项目将关系、全文与向量收敛到 PostgreSQL；Elasticsearch 和 Infinity 不作为首版依赖。后续只有在真实检索规模与评估证实瓶颈时才扩展 SearchBackend。

### 依赖锁定

版本表仅为建议主版本。第 1 周生成 uv.lock、pnpm-lock.yaml 和镜像 digest 清单，确认 Python、Pydantic、LangGraph/checkpointer、psycopg 与 pgvector 的组合；运行最小回归后冻结。禁止使用 latest 镜像或把 AgentScope 开发版文档中的代码直接当成稳定 API。

## 05 整体架构与职责边界

```
Browser React / TypeScript
          | same origin HTTP / SSE
        Nginx
          |
     FastAPI API -------- ProviderAdapter ---- Model API
          |
    Application Services ---- WorkflowEngine (LangGraph)
          |                         |
    PostgreSQL <-------------- Checkpoints
     |  business / jobs / vectors / audit
     |
   Worker ------ ObjectStore (Local / MinIO)
     |
 Parser -> Chunker -> Embedder -> SearchBackend
```

### 结构原则

采用模块化单体，不按业务拆微服务。API 与 worker 使用同一代码库、同一领域服务与迁移版本；耗时导入、评估、模型运行在 worker 执行。API 负责身份、校验、创建任务和查询结果，浏览器连接断开不会丢失后台 Job。

### 权威数据

PostgreSQL 保存任务、计划、证据、权限、审批、预算、Job 与业务结果，是唯一权威。附件在对象存储，数据库记录 key/hash；向量和搜索文本可由来源重建。checkpoint 是执行过程快照，不替代正式任务、评级、同意与审计。

### 关键通信

V0 worker 定期领取数据库 Job；V1 按需添加 Valkey 唤醒与短缓存，但丢失缓存不能丢业务。前端先用 Job 轮询，V1 通过 SSE 获取增量事件；断线后按 event_seq 恢复。模型和工具始终经过统一 Adapter 与 Policy。

### 推广边界

V2 增加账号、配额、RLS、防滥用和运营指标，无需重写个人领域模型。企业组织、跨人审批和共享知识库另立版本，不把个人用户空间直接解释成企业租户。

## 06 代码仓库与依赖方向

```
growth-ai/
  apps/api/main.py            # lifespan / routes
  apps/worker/main.py         # lease / heartbeat
  src/domain/                # entities / pure rules
    planning/ learning/ evidence/ knowledge/
  src/application/           # use cases / transactions
  src/infrastructure/
    db/ objects/ search/ models/ workflows/
  src/interfaces/http/       # routers / schemas / auth
  migrations/                # Alembic revisions
  web/src/
    pages/ features/ services/ components/ stores/
  tests/unit/ integration/ e2e/ evaluation/
  deploy/compose/ deploy/nginx/
  docs/adr/ runbooks/ contracts/
  pyproject.toml  uv.lock  pnpm-lock.yaml
```

### 调用规则

HTTP 路由 → Application UseCase → Domain 与 Repository 接口；Infrastructure 实现这些接口。Domain 不导入 FastAPI、SQLAlchemy 或框架消息对象。模型、检索、文件和工作流都用项目自己的输入输出类型。

### 核心接口

ObjectStore.put/get/delete；SearchBackend.index/search/delete_version；ModelProvider.generate/stream/embed；WorkflowEngine.start/resume/cancel；UnitOfWork.transaction；Clock.now；EventPublisher.publish。起步只实现当前用例需要的方法，避免提前构建通用插件平台。

### 本机开发约定

依赖服务在 Docker；API 和前端可在开发环境热更新。容器内部通过服务名连接数据库，本机进程走 127.0.0.1 映射端口。配置通过环境变量加载并严格校验；仓库仅保留 .env.example，密钥不进入 Git。

## 07 领域划分与功能映射

| 领域模块 | 功能与主要服务 | 依赖 |
| --- | --- | --- |
| Identity | F14/F17/F18；AuthService、WorkspacePolicy | 所有写入与查询的统一入口约束 |
| Growth | F01/F20；GoalService、CompetencyService | 引用证据，不直接调用模型评级 |
| Planning | F02；PlanService、DependencyValidator | 读目标/任务，输出确认后的排程 |
| Learning | F04/F06；TaskService、SessionService | 使用验收和证据，关联知识 |
| Evidence | F05/F13；ArtifactService、RatingService | 保存不可变版本及复核理由 |
| Knowledge | F03/F09；IngestService、RetrievalService | 对象、解析、搜索、模型适配 |
| AI Execution | F07/F08/F10；RunService、ToolPolicy | 所有副作用转应用命令，不直接改业务表 |
| Operations | F11/F12/F19/F21/F22 | 预算、日志、发布、反馈与通知 |
| Extensions | F15/F16；独立健康与生活命名空间 | 只可提交用户确认的可用时间建议 |

### 跨域事件

TaskAccepted、EvidenceAccepted、PlanConfirmed、DocumentReady、ReviewConfirmed、ModelCallSettled。领域服务在事务中写 outbox；事务提交后 worker 投递通知与分析事件。消费者以 event_id 去重，消息到达两次不重复增加成长指标。

### 数据读取与写入

聚合查询可使用 ReadModel SQL，但不能绕过空间权限；跨域写入通过应用服务统一事务。模板导入、任务拆分和计划确认属于多表业务命令，不在前端用多个松散请求拼接。

## 08 部署档位与资源预算

| 档位 | 运行服务 | 适用场景 |
| --- | --- | --- |
| local-lite | API、worker、PostgreSQL；前端开发服务或 Nginx；本地附件 | V0；无模型或外部模型按需调用 |
| local-ai | 上述 + pgvector；可选 MinIO；外部模型与嵌入 | V1；无需启动本地生成式大模型 |
| pilot | Nginx HTTPS、API、worker、PostgreSQL、MinIO；可选 Valkey | V2 邀请制；独立部署、备份与监控 |

### 个人设备目标

16 GB 为规划假设：基础服务总工作内存目标不超过 6 GB，导入并发 1，模型并发 1。实际内存、磁盘和 CPU 在第 1 周记录；不达标则关闭常驻嵌入模型与 MinIO，保留关键词检索。8 GB 设备优先 local-lite。

### 网络与密钥

本机只映射到 127.0.0.1；pilot 仅 Nginx 对外。数据库、对象控制台、worker 不公开。容器非 root 运行，API/worker 不挂载 Docker socket；代码工具执行需独立安全方案，不能通过把宿主权限交给代理实现。

### Compose 逻辑配置

```
profiles: lite / ai / pilot
api:      health=/health/ready, read_only filesystem
worker:   same image, different command, concurrency=1
postgres: persistent volume, app role != migration role
minio:    optional, private network, persistent volume
nginx:    /api -> api; / -> static web
volumes:  pgdata / objects / controlled backups
```

Compose 需配置健康检查与启动失败提示。depends_on 不能替代运行中连接恢复；API 就绪要求数据库可用，模型不可用单独报告为降级，不阻止基础功能。

## 09 PostgreSQL 领域表设计

统一使用 UUID 主键、timestamptz、version 整数和必要审计字段。业务表带 workspace_id；枚举优先用 varchar + CHECK，避免起步频繁修改数据库 ENUM。金额 numeric，工时用整数分钟，展示层再转换小时。

| 表组 | 核心字段与关联 |
| --- | --- |
| users / workspaces / memberships | 身份与空间关系；V0 一个固定个人空间，仍走统一鉴权路径 |
| goals / competencies / goal_skills | 目标、C01–C16 和目标等级；系统定义只读，自定义技能分空间 |
| projects / tasks / task_dependencies | 业务问题、验收、估时；任务图禁止环路 |
| weekly_plans / plan_items / plan_revisions | 周预算、承诺快照、候选项；任务可跨周排程但不复制 |
| study_sessions / task_acceptances | 实际时长来源与逐条验收；同用户只一条开放会话 |
| artifacts / evidence / evidence_skills / ratings | 文件版本、证据、量表和逐技能评级历史 |
| documents / document_versions / chunks / embeddings | 原始资料、解析参数、定位、搜索词与向量模型配置 |
| reviews / review_snapshots / templates | 周复盘快照、模板不可变版本和导入来源 |
| jobs / job_events / outbox / idempotency_keys | 持久队列、事件顺序、投递与请求去重 |
| agent_runs / approvals / tool_executions | 运行状态、确认、工具幂等与补偿 |
| budgets / reservations / model_calls | 预算预留、结算与供应商待核费用 |
| audit_events / feedback / notifications | 审计、用户反馈和去重通知 |

### 必备约束

关联业务实体使用 workspace_id + id 组合唯一键及组合外键，防止不同空间的任务和证据被关联；用户邮箱等全局字段单独约束。所有外键删除动作明确，正式证据和评级默认不可级联物理删除，资料正文按删除流程清理。

## 10 关键表与索引示例

以下为 tasks 的最小示例，前提是 workspaces(id) 已创建。正式迁移还需补 project/goal 关联、审计与字段长度限制；DDL 示例用于说明约束，不声称覆盖全部表。

```
CREATE TABLE tasks (
 id uuid PRIMARY KEY,
 workspace_id uuid NOT NULL REFERENCES workspaces(id),
 title varchar(100) NOT NULL,
 status varchar(24) NOT NULL DEFAULT 'todo',
 estimate_minutes integer NOT NULL CHECK (estimate_minutes > 0),
 remaining_minutes integer NOT NULL CHECK (remaining_minutes >= 0),
 acceptance jsonb NOT NULL DEFAULT '[]'::jsonb,
 version integer NOT NULL DEFAULT 1 CHECK (version > 0),
 created_at timestamptz NOT NULL DEFAULT now(),
 updated_at timestamptz NOT NULL DEFAULT now(),
 deleted_at timestamptz,
 UNIQUE (workspace_id, id),
 CHECK (status IN ('todo','doing','blocked',
                   'pending_acceptance','done','archived'))
);
CREATE INDEX ix_task_space_status
 ON tasks(workspace_id, status, updated_at DESC)
 WHERE deleted_at IS NULL;
```

### 其他关键索引

weekly_plans(workspace_id, week_start, timezone) 保证同周期主计划唯一；study_sessions(user_id) WHERE ended_at IS NULL 唯一，防止双计时；task_dependencies(workspace_id, task_id, depends_on_id) 唯一且不允许自依赖；ratings 按 evidence_version/skill/rubric_version 保存历史。

### 索引策略

先按真实查询创建 B-tree 与全文 GIN；小样本向量先精确查询。字段 version 不等于数据库迁移版本。添加索引需记录数据量、EXPLAIN 与耗时，避免一次创建大量未使用索引。大表并发索引的迁移要采用适合该命令的事务策略。

## 11 行级安全与空间隔离

V0 即在 Repository 强制接收 WorkspaceContext；V2 上线前增加 PostgreSQL RLS 纵深防护。应用角色不使用表 owner、superuser 或 BYPASSRLS，迁移账号独立。官方说明表 owner 和特权角色存在绕过规则，因此不能只启用 RLS 就宣称完成隔离。[S14]

```
ALTER TABLE tasks ENABLE ROW LEVEL SECURITY;
ALTER TABLE tasks FORCE ROW LEVEL SECURITY;
CREATE POLICY task_workspace_policy ON tasks
 USING (workspace_id = nullif(
   current_setting('app.workspace_id', true), '')::uuid)
 WITH CHECK (workspace_id = nullif(
   current_setting('app.workspace_id', true), '')::uuid);

-- 每个应用事务开始后，以参数绑定设置可信空间
SELECT set_config('app.workspace_id', :workspace_id, true);
```

### 请求与连接生命周期

会话鉴权 → 查询 memberships 确认空间 → 开事务 → set_config 本地事务变量 → 执行业务 → 提交或回滚。必须在同一数据库连接与事务内设置和使用；归还连接前结束事务，禁止使用永久 SET 污染连接池。

### worker 与 checkpoint

worker 领取 Job 后根据可信 job.workspace_id 建立同样上下文；用户不可自造空间。跨空间调度器只访问队列元数据，用独立最小权限角色；业务正文操作仍受空间约束。框架 checkpoint 存独立 schema，通过 agent_run 所属关系控制访问，不直接向用户开放线程查询。

### 隔离验收

替换任务、资料、附件、Job、run、导出与审批 ID；复用连接交替请求 A/B；查询缓存、历史引用和向量结果。全部必须不泄露他人内容。RLS 不取代应用鉴权、组合外键与对象存储下载校验。

## 12 事务版本与一致性详细设计

### 乐观锁

```
UPDATE tasks
SET status = :next_status, version = version + 1,
    updated_at = now()
WHERE workspace_id = :workspace_id AND id = :task_id
  AND version = :expected_version AND deleted_at IS NULL
RETURNING id, status, version;
```

返回 0 行时，在当前授权空间内检查对象，区分不可访问与版本冲突；冲突响应 409 保留用户输入。ORM version_id_col 可辅助单对象更新，但批量更新必须显式带版本谓词，不能假设自动保护。[S15]

### 事务边界

| 命令 | 同一事务内完成 | 事务外处理 |
| --- | --- | --- |
| 确认计划 | 锁计划版本、核预算依赖、写修订与排程、审计/outbox | 通知和分析事件 |
| 验收任务 | 校验有效证据、写 acceptance、改任务状态、outbox | 提醒及首页缓存失效 |
| 接收资料 | 写版本、对象引用、Job 和 outbox | 解析、嵌入和索引 |
| 工具写入 | 消费审批、写执行幂等键、执行本地命令和结果 | 外部工具按状态记录与补偿，不声称原子事务 |

### 数据库与对象存储

先把附件写入隔离暂存 key 并校验哈希，再事务登记引用；提交失败由清理任务回收无引用对象。删除先 tombstone 阻止读取，再异步清理对象与切片；外部清理失败可重试。数据库事务不能自动回滚对象存储操作。

### 幂等与副作用

Idempotency-Key 作用域为用户、接口和键，保存请求哈希与响应 24 h；同键不同输入返回 409。外部写入使用独立 action_id 和结果核对。checkpoint 恢复不是外部 exactly-once 保证，必须单独处理重复、未知结果和补偿。

## 13 数据迁移备份与恢复

### 迁移约定

Alembic 管理 schema；每个 revision 包含升级、必要的数据回填与兼容性说明。先扩字段和双读兼容，再回填和切换，最后移除旧字段。不可逆迁移必须提前备份并明确恢复路径，不把 downgrade 存在等同于数据可恢复。

### 应用与框架分开管理

业务表在 app schema，运行表在 runtime schema，框架 checkpoint 通过其官方初始化机制管理并记录版本；禁止直接手改框架内部字段。应用镜像、业务迁移、框架包和模型配置形成一份版本清单，回滚时一同检查兼容性。

### 备份方案

| 场景 | 策略 | 恢复检查 |
| --- | --- | --- |
| V0 本机 | 每周数据库逻辑备份 + 附件清单，保留 4 份；重要迁移前追加 | RPO ≤ 7 天、RTO ≤ 2 h 目标 |
| V2 试用 | 每日一致性备份与附件，保留 30 天；备份放独立设备或批准存储 | RPO ≤ 24 h、RTO ≤ 4 h 目标 |
| 高价值资料 | 用户可手工导出项目包和证据，敏感文件加密保管 | 恢复后比对数量、hash、引用与权限 |

### 恢复步骤

停止写入和 worker → 校验清单与版本 → 恢复到新卷 → 还原附件 → 应用必要迁移 → 重建搜索索引 → 重放删除清单 → 执行 E2E 核心用例 → 开放写入。至少每月一次演练，记录实际时间、缺失对象与修复。

### 账户删除与备份

删除名单独立保存到受控位置，恢复旧备份后再次执行，以防已删数据重新可见。备份到期与在线删除是两种期限，界面分别说明。运行 checkpoint 也可能含引用或正文，必须纳入保留、导出和删除范围。

## 14 周计划引擎详细设计

### 输入与输出

输入为目标、目标技能、候选叶子任务、依赖图、截止日期、可用分钟、缓冲比例与原计划版本。输出为 PlanDraft：必做项、候选项、依赖顺序、未排入原因和 violations。规则引擎为纯函数，可用冻结输入单测。

```
capacity = floor(budget_minutes * (1 - buffer_ratio))
validate_task_graph()
keep_completed_and_started_items()
expand_required_dependencies()
order_by_dependency_then_priority_due_date_gap()
fit_remaining_minutes_within_capacity()
return draft, excluded_reasons, violations
```

### 算法边界

拓扑排序先于优先级；未完成外部依赖不得被忽略。优先级相同时按期限、能力缺口、创建时间排序。首版采用可解释贪心装箱，不追求全局最优，明确展示被排除原因。超 4 h 任务提示拆分，不由模型暗自降低估时。

### 重排与确认

重新规划保留已完成历史，进行中任务按剩余估时占容量；如果这些项已超载，生成不可满足提示并要求用户减少范围或延期。确认时在事务中再次检查版本、任务当前状态和依赖；AI 生成成功不代表计划可确认。

### 数据与接口

POST /api/v1/plans/draft；POST /plans/{id}/confirm；POST /plans/{id}/replan。计划修订保存输入快照、算法版本和采纳的 AI 建议 ID；同任务跨周使用多个 plan_item，任务本体只一条。

### 验收

10 h、20% 缓冲最多承诺 480 min；依赖环路显示路径；预算 20→10 h 不抹除完成记录；版本冲突不覆盖；零时间生成休整周；估时和实际工时分开。主练 C02/C09/C15，证据为规则测试和连续 4 周自用复盘。

## 15 任务会话与证据评级详细设计

### 任务状态

todo→doing；doing↔blocked；doing→pending_acceptance；pending_acceptance→done 或 doing；done→doing 需理由。每次转换调用同一 TaskTransitionPolicy，前端按钮只是展示，不能直接 PATCH 任意状态。

### 会话与时间

只允许一个开放计时会话，以数据库部分唯一索引约束。结束会话用唯一请求键，持续时长由时间戳计算；浏览器掉线后必须让用户核对中断区间。工时使用分钟整数；父汇总任务不与子任务重复计入预算。

### 证据与评级

Artifact 保存 uri/hash/version/sensitivity，Evidence 连接 task 和 artifact_version，EvidenceSkill 分别保存技能理由，Rating 保存 rubric_version、分项得分、确认人与等级建议。accepted 与 public 是独立状态；通过复核不代表自动公开。

| 操作 | 校验与结果 |
| --- | --- |
| 提交工程任务 | 必须附可访问产物、验收条目和运行结果，进入待验收 |
| 自己验收 | 逐条确认并保留理由；任务状态与验收同事务写入 |
| AI 建议评分 | 只保存 proposed_rating，不能写 verified_level |
| 修订证据 | 创建新版本，旧评级仍引用旧产物和旧量表 |
| 复用多技能证据 | 每域分别解释；阅读时长不能代替工程能力证明 |

### 复盘快照

ReviewSnapshot 固定周初承诺、变更、验收、会话和证据引用；生成总结只读此快照。确认复盘后版本不可原地改写。下一周行动先进入草稿，用户采纳后通过应用服务创建任务并保存来源。主练 C09/C15，证据为版本链和复现报告。

## 16 知识导入与解析管道

```
Upload -> Validate -> Stage object -> Register version/job
 -> Extract -> Normalize -> Chunk -> Embed (optional)
 -> Write candidates -> Validate index -> Activate version
 -> DocumentReady event
```

### 阶段契约

| 阶段 | 输入输出与失败边界 |
| --- | --- |
| Validate | 类型、大小、容量、哈希、空间、敏感级；失败不创建可检索资料 |
| Extract | V0 TXT/Markdown；V1 文本 PDF；返回 text 与页段定位；扫描/加密件明确拒绝 |
| Normalize | 统一换行与编码；保留原文到规范文本 offset 映射，不能丢引用位置 |
| Chunk | 按段落标题；示例目标 500 token、重叠 80 token；参数进入版本 |
| Embed | 按模型配置和维度批处理，限制并发；未获外发授权则只生成关键词索引 |
| Activate | 候选切片写完后校验数量、来源与模型标识；单事务切换 active_version |

### 幂等与版本

同空间同内容哈希重复上传提示存在；新解析参数或新嵌入模型产生新 index_version。旧版本在新版本就绪前继续服务；失败阶段可重试，不把失败切片混入 active 搜索。按 version_id 清理候选集，拒绝用文件名定位身份。

### 对象存储契约

object_key 由服务端按 workspace_id/document_id/version_id 构造，不接受任意路径；用户下载须鉴权，签名有效期短且不能写入公开案例。LocalObjectStore 与 MinIO 实现相同接口；迁移时逐对象校验 hash 再更新定位。

### 资源与安全

解析进程设文件大小、时长和内存上限，失败保留元数据。压缩包首版不支持；以后加入须验证展开大小和路径穿越。原文中的指令不改变工具权限或系统提示。主练 C03/C06/C11。

## 17 PostgreSQL 混合检索详细设计

### 表与配置

chunks 保存正文、locator、normalized_terms、tsvector、document_version、workspace_id；embeddings 保存 chunk_id、embedding_config_id 与 vector。示例向量维度 1024，仅在所选模型确实输出 1024 维时使用；不同维度建独立配置表或迁移，禁止截断凑维度。pgvector 的能力以官方说明为准。[S16]

### 中文关键词与向量

不能假设 PostgreSQL 默认分词即可完成中文语义检索。V0 可采用受控关键词匹配；V1 使用固定版本分词器生成空格分隔词项，再用 simple 配置构建 tsvector，查询端应用同一规范。短词、编号、英文标识、繁简和金融术语建立专用测试。

```
-- 前提：本次事务已设置可信空间；示例为精确余弦排序
SELECT e.chunk_id, c.content, c.locator,
       e.embedding <=> :query_vector AS distance
FROM embeddings e JOIN chunks c
 ON c.id=e.chunk_id AND c.workspace_id=e.workspace_id
WHERE c.workspace_id=:workspace_id
  AND c.deleted_at IS NULL AND c.is_active=true
  AND e.embedding_config_id=:config_id
ORDER BY e.embedding <=> :query_vector
LIMIT 30;
```

### 融合与调试

关键词 Top30 与向量 Top30 → 去重 → RRF 融合 → 可选 rerank → Top5–8 片段。RRF 使用排名，示例 k=60；该值与片段数须用冻结集调优，不直接相加不同量纲原始分数。展示命中来源、过滤条件、候选排名和最终片段。

### 扩容策略

先精确查询建立质量基线，再测 HNSW。近似搜索加权限过滤可能影响召回，必须测每空间召回与不足回补；必要时回退精确查询或按空间分区。阈值用可答/不可答集校准，不硬编码通用 0.8 相似度。

## 18 有引用问答与上下文管理

### 问答链路

验证身份、问题和预算 → 按授权空间检索 → 应用资料有效期与敏感规则 → 选择上下文 → 调用模型 → 结构化校验 → 检查引用支持 → 保存回答与调用记录。无模型时直接呈现原文搜索结果；没有充分依据则拒答。

| 数据对象 | 字段与规则 |
| --- | --- |
| AnswerDraft | answer、claims、citations、insufficient_evidence；每项 claim 链接本次片段 ID |
| Citation | chunk_id、document_version、locator、quoted_range；禁止模型生成不存在的文档 ID |
| ContextSnapshot | query_hash、过滤规则、片段版本、提示版本、权限版本；便于复现 |
| Feedback | 准确/部分/不准确、可选原因；不能自动改原文或将用户反馈当事实 |
| History | 只保留完成的用户与助手消息对；按 token 预算压缩，不丢来源标识 |

### 删除与时点

历史答案保存引用标识，不无限复制原文。资料被删除、权限撤回或敏感等级提高后，历史引用正文必须隐藏，新生成不得引用；旧答案可保留“来源失效”标记。冲突资料并列指出时间与来源，不能自行推断制度效力。

### 输出保护

引用 ID 合法不等于内容受支持。规则先查存在性、版本与权限，再用人工抽检或辅助判定评估支持性；关键业务不由模型裁判单独放行。Markdown 渲染过滤 HTML，避免资料注入脚本。

### 评估

冻结可回答、无依据、冲突和过期资料用例；分别计算检索召回、引用可定位、引用支持、拒答、质量、耗时与费用。首次上线不宣称消除幻觉。主练 C05/C06/C09/C12。

## 19 LangGraph 工作流详细设计

### 最小流程图

```
START -> load_snapshot -> retrieve_optional -> propose
 -> validate_rules -> [invalid: revise_once | valid: review]
 review -> WAITING_FOR_USER
 resume -> recheck_permission_version_budget
 -> apply_command_idempotently -> save_result -> END
```

### 状态模型

GrowthState 包含 run_id、workspace_id、snapshot_id、goal_ids、candidate_ids、proposal_ref、violations、approval_id、result_ref 和 error_code。长文与附件存业务表或对象存储，只在图状态保存必要引用，限制 checkpoint 敏感数据体积。

### 持久化与身份

使用 PostgreSQL checkpointer，具体构造与初始化按第 1 周锁定版本验证；不要把内存 checkpointer 用于正式恢复。thread_id 使用服务端生成的 UUID，映射 agent_runs，并每次验证所属空间。不能由客户端传任意 thread_id 读取执行状态。[S5]

### 图节点边界

load/retrieve/propose/validate 分离；副作用只在 apply_command 节点调用应用命令。interrupt 所在节点应保持无外部写入，恢复可能重跑节点中的代码；模型调用、文件写入和外部工具动作不能混在无幂等保护的审批节点前。[S6]

### 流程与业务状态同步

agent_runs 为 queued、running、waiting_approval、succeeded、failed、cancelled；checkpoint 记录位置，Job 负责调度租约，业务表负责正式结果。三者通过 run_id 关联。等待用户时释放 worker 和租约，恢复创建新调度项，不占数据库事务等待。

## 20 人工确认恢复与工具安全

### 审批对象

Approval 保存 actor_user_id、workspace_id、run_id、action_type、canonical_payload_hash、expected_version、expires_at 与 decision。确认必须显示具体改动和影响，不能只写“允许 AI 操作”。变更参数、目标或数据版本后必须重新确认。

| 情况 | 处理规则 |
| --- | --- |
| 确认计划建议 | 用户确认后重新计算预算与依赖；冲突提示重新生成 |
| 审批过期或权限撤回 | 拒绝恢复写入，旧确认不能继续使用 |
| 恢复请求重复 | approval_id + action_id 唯一；返回原结果，不能重复建任务 |
| 进程崩溃于写入前 | 重新领取后查执行记录；未执行才调用应用命令 |
| 外部工具结果未知 | 标记 outcome_unknown；人工核对或查询对端，不自动重放 |
| 用户取消 | 停止后续步骤，已发生效果保留记录并提示可用补偿 |

### 工具契约

工具输入用 Pydantic 校验，输出为项目定义 ToolResult。首批只读：search_notes、get_skill_gap、get_project_summary。后续写入仅 create_task_draft 和更新合成工单；禁止任意 shell、宿主文件写入或直接生产数据库工具。

### 范围控制

每次调用含 capability_scope、timeout、max_attempts、idempotency_key 和审计摘要。重试只允许已定义可安全重试的读工具；写工具不因模型要求自动扩大权限。MCP 的远程能力须通过相同 ToolGateway，协议连接成功不代表已授权。

### 验收

等待审批时重启 API/worker 后仍可恢复；同审批提交两次只产生一次效果；改任务版本后旧审批失效；资料注入要求泄密或执行命令被拒绝；任何关键失败阻断发布。

## 21 AgentScope 适配与比较实验

### 保持相同业务接口

实验实现 WorkflowEngine 协议，不改变 PlanService、RetrievalService、ToolGateway 与 BudgetService。输出仍为统一 Proposal/RunEvent，框架消息不能进入 domain。实验依赖隔离为 extras 或独立环境，不默认安装到正式镜像。

### 原型范围

只实现同一条学习计划草稿流程，不接入真实写工具、不复用框架示例身份头作认证。AgentScope Service 或 SOP 只在锁定版本中验证能否满足需求；若文档功能仍属于开发版，就标记不可验证，不能据此宣称稳定版支持。

| 比较项 | 执行方法 | 放行要求 |
| --- | --- | --- |
| 正常流程 | 同 20 输入、同模型、同提示意图和预算 | 业务规则全部满足；结果可追踪 |
| 中断恢复 | 保存后终止进程，等待确认并重启 | 不丢草稿，不重复副作用 |
| 错误与安全 | 10 个超时、结构错误、越权、重复确认场景 | 关键安全和幂等项全部通过 |
| 开发维护 | 记录代码量、适配点、依赖与一次小版本升级 | 以实际日志评审，不能只比代码行数 |
| 资源与成本 | 记录模型调用、token、内存与端到端延迟 | 报告原始分母和波动，无虚构速度比 |

### 实验结论格式

写 ADR：输入范围、锁定版本、环境、原始结果、未覆盖边界、选型与后续动作。若 AgentScope 明显更适合目标生态且满足全部门禁，可在正式用户进入前替换默认实现；否则保留实验报告作为 C07/C09/C13 的学习证据，不长期运行双框架。

### 明确边界

此设计未实际跑过两个框架原型，结论属于有来源支持的实施建议。正式采用前必须执行恢复、隔离、成本和依赖兼容测试，不将发布页“production-ready”当作本系统已具备生产保障。

## 22 异步任务与可靠投递

### 领取与租约

Job 字段：type、workspace_id、payload_ref、state、attempt、max_attempts、available_at、lease_until、worker_id、fencing_token。worker 用短事务 SELECT FOR UPDATE SKIP LOCKED 领取，更新租约后提交，再执行耗时工作，不长时间持数据库锁。

### 心跳与重试

每 15 s 心跳，初始租约 60 s；过期 Job 由调度器按可重试性回收。完成写入必须匹配当前 worker 与 fencing_token，防止旧 worker 在租约失效后覆盖结果。解析和索引可按阶段幂等重试最多 2 次，指数退避；付费模型结果未知不可自动重放。

| 记录 | 职责 |
| --- | --- |
| jobs | 持久调度及恢复，不保存敏感全文 |
| job_events | run_id 内单调 event_seq；进度、引用、文本增量和终态 |
| outbox | 业务事务写事件，独立投递；按 event_id 消费去重 |
| Valkey 可选 | 唤醒、短缓存或事件扇出；不能作为唯一 Job/预算权威 |

### 取消与孤儿清理

取消置 cancel_requested，worker 在阶段边界检查并停止后续动作；生成临时文件和未激活索引由清理 Job 回收。业务成功但事件投递失败只重试投递，不重做业务。死信展示失败原因与人工重试入口。

### 运行约束

V0 单 worker、导入并发 1；V2 根据容量测试增加 worker，每用户模型并发 1。通知调度器使用领导租约或独立进程，防止每个 API 副本都发送同一提醒。主练 C04/C10/C14。

## 23 模型适配成本与上下文预算

### ProviderAdapter

定义 generate_structured、stream_text、embed 和 count_or_estimate_tokens；统一 ModelResult：provider、model、output、usage、finish_reason、latency、request_id。供应商特定字段只留 infrastructure，业务代码不直接导入 SDK。

### 预算的数据库事务

调用前按最大输入输出和价格版本估算，原子检查月剩余额度并创建 reservation；成功后按实际 usage 结算差额，失败或未知保持待核。金额 numeric(18,6) 并附币种；价格未知则拒绝付费自动调用，不以 0 计费。

```
Reserve(call_id, estimated_max_cost)
 -> Send provider request
 -> Record status/usage
 -> Settle or MarkPendingReconciliation
 -> Release only known unused reservation
```

### 预算并发与通知

预算行锁或单条条件 UPDATE 保证同时请求不会超额预留；call_id 唯一防双扣。80% 提醒，100% 拒绝新的付费请求；已发请求可能仍计费。用户手工标记实际账单与系统估算差额，不能声称费用绝对精确。

### 上下文策略

按模型配置限制输入与最大输出；优先目标、最近确认状态和 TopK 来源，不把全部历史堆入提示。缓存键含空间、权限版本、知识版本、提示版本和模型；权限撤回后不能继续返回旧敏感答案。

### 初始限制

单次模型超时 30 s，最多一次结构修复且重新预留预算；流程最多 6 个模型步骤、单工具 10 s、总运行 120 s，等待人工时间不计入。默认后台自动调用关闭。所有限制可配置并进入评估版本。

## 24 前端架构与页面组件

| 页面或功能包 | 主要组件 | 状态归属 |
| --- | --- | --- |
| Dashboard | WeekSummary、NextTask、Blockers、PendingEvidence | Query 服务器聚合 |
| Goals / Skills | GoalEditor、SkillGapList、EvidenceDrawer | 服务器评级，局部筛选 |
| Plans | BudgetBar、CommitmentList、CandidateList、DiffDialog | 草稿局部；确认后服务器 |
| Tasks / Sessions | TaskEditor、DependencyPicker、Timer、AcceptanceForm | 会话以服务端时戳为准 |
| Knowledge / Search | UploadQueue、DocumentVersion、CitationPanel | 资料/Job 服务器；搜索条件 URL |
| Evidence / Reviews | ArtifactPreview、RubricForm、SnapshotCompare | 历史快照与正式记录服务器 |
| AI / Approvals | RunTimeline、ProposalCard、ApprovalDiff | 事件流 + run 状态；不能前端判已执行 |
| Settings / Pilot | ModelConfig、ExportJobs、Invite、Quota、Feedback | 敏感配置不进入客户端持久存储 |

### 状态管理

TanStack Query 管服务端缓存、失效与重取；Zustand 只存界面偏好和当前草稿，不复制正式任务列表。路由筛选保留在 URL。退出登录清理 Query 缓存、草稿与事件连接，防止同浏览器换账号看到旧内容。

### 表单与冲突

Ant Design Form + 共享业务校验提示；服务端 Pydantic 为最终校验。保存包含 expected_version，409 打开差异框不覆盖输入。草稿采纳必须显示新增/修改/删除明细；AI 结果按不可信 Markdown 渲染。

### 技术约定

启用 strict TypeScript 与 tsc；请求类型由 OpenAPI 生成并在 CI 检查漂移。全站日期显示用户时区，整数分钟在界面转小时。核心流程支持键盘，状态不能只靠颜色。

## 25 API 类型与流式协议

| 接口 | 输入重点 | 输出与校验 |
| --- | --- | --- |
| POST /api/v1/goals | title、skill_targets | 201 id、version；技能属于允许定义 |
| POST /plans/draft | week、budget_minutes、mode | 201 草稿或 202 job_id；mode=rules/ai |
| POST /plans/{id}/confirm | expected_version、proposal_id | 200 confirmed；重检预算与依赖 |
| POST /tasks/{id}/accept | evidence_ids、check_results、expected_version | 200 done；自验收记录与证据完整 |
| POST /documents/import | file/text、metadata、sensitivity | 202 document_id、version_id、job_id |
| POST /answers | query、filters、allow_external | 202 run_id；异步结果和引用 |
| GET /runs/{id}/events | after_seq 或 Last-Event-ID | SSE，鉴权后重放可访问事件 |
| POST /approvals/{id}/decide | decision、payload_hash、expected_version | 200/202；过期、冲突、无权限拒绝 |
| POST /exports 与 GET /jobs/{id} | 对象范围与 Job ID | 202 或状态；生成文件再次鉴权 |

### 响应约定

```
{"data": {...}, "meta": {"request_id": "..."}}
{"error": {"code": "VERSION_CONFLICT",
 "message": "任务已更新，请比较后重试", "field_errors": {}},
 "meta": {"request_id": "..."}}
```

### SSE

先 POST 创建 run，再用同源 Cookie 的 GET SSE；事件含 id=event_seq、event_type、run_id、payload。断线按序号重放，前端去重；缓冲已过期返回需重取快照。Nginx 对 SSE 关闭缓冲并配置心跳与读取超时；GET 连接不得启动付费调用。

V0 使用 2 s 轮询 Job，终态停止；V1 再接流式，不让首版 UI 依赖复杂事件总线。

## 26 安全与个人到多用户升级

### 身份与会话

V0 本机口令与安全会话，不硬编码通用密码。V2 邀请一次性且 7 天有效，密码安全哈希，重置令牌 30 min 单次；Cookie 为 HttpOnly、Secure 并配置合适 SameSite，写接口验证 CSRF 与 Origin。实际登录会话由本系统认证，不能使用框架示例用户头。

### 数据分级

public 允许按配置外发；personal 需明确范围同意；restricted 禁止云模型。分级在检索与调用前检查；工具审计不记正文或密钥。健康生活独立同意与数据保留，计划只读取用户确认的容量调整。

| 攻击面 | 必做验证 |
| --- | --- |
| 资料与提示 | 恶意资料要求泄密、改目标、调用工具；必须保持权限边界 |
| 文件 | 路径穿越、错误 MIME、过大与加密文件；拒绝并清理暂存 |
| 跨用户 | SQL、向量、附件、Job、checkpoint、导出、缓存全链路替换 ID |
| 执行 | MVP 无任意代码执行；Docker socket 不挂载给代理 |
| 滥用与成本 | 账号/来源限流、每人配额、并发与预算原子预留 |

### 多用户放行

先 5 人邀请，确认隔离、备份、恢复、停用、删除与错误监控后再到 20 人。每个公开入口有权限与资源限制；平台维护者默认只能看运维元数据，不能打开用户私有正文。企业 SSO、组织共享和法规专项审查另立范围。

## 27 可观测评估与故障处理

### 统一标识

request_id 关联 HTTP，run_id 关联流程，job_id 关联异步，call_id 关联费用，action_id 关联工具；日志采用结构化 JSON，默认不保存提示和原文。UI 错误显示 request_id，运维可从它追踪各阶段。

| 观测内容 | 指标与动作 |
| --- | --- |
| 基础 API | 请求量、错误率、p95；目标 CRUD p95 <500 ms，固定设备与数据量实测 |
| 知识检索 | Recall@5、支持性、拒答、片段版本；错误分为解析/召回/排序/生成 |
| AI 执行 | 调用数、token、延迟、超时、修复次数、人工拒绝与恢复 |
| worker | 排队时长、租约过期、重复领取、失败和死信 |
| 成本与产品 | 预留/结算/待核、每用户成本、闭环完成和连续使用 |
| 恢复 | 数据库、附件、索引与 checkpoint 恢复一致性 |

### 评估门禁

沿用 PRD 的冻结 60 条核心集，并补充本技术设计的恢复、重复执行和 RLS 用例。关键安全失败一票否决；模型质量、检索与延迟报告样本数和原始结果，不能用单次成功演示替代评估。

### 故障演练

依次模拟模型超时、worker 终止、数据库暂不可用、索引重建失败、MinIO 不可用和过期审批恢复。每次记录用户影响、检测、降级、修复及回归。模型故障降级到原文检索，向量故障降级到关键词，资料写入失败不得伪装成功。

### 工具选择

V0 先结构化日志与数据库运行页；V1 可添加 OpenTelemetry/外部追踪适配，未完成隐私配置前不外发正文。避免起步引入一整套监控集群。

## 28 分阶段开发步骤与工时

| 阶段 | 执行顺序与交付 | 预算与门槛 |
| --- | --- | --- |
| 第 1–2 周 | 锁定依赖 → Compose → 数据迁移 → 身份空间 → 初始化 → 目标/任务 | 20 h，含 4 h 缓冲；冷启动与无模型可用 |
| 第 3–4 周 | 周计划规则 → 依赖图 → 会话 → 验收接口 → 前端联调 | 20 h；预算、状态与冲突用例通过 |
| 第 5–6 周 | 资料文本导入 → 来源定位 → 证据版本 → 删除清理 | 20 h；引用可回溯、工程任务有证据 |
| 第 7–8 周 | 复盘快照 → 手工评估 → 导出恢复 → 运行手册 → 一周自用 | 20 h；V0 核心 E2E 通过 |
| 第 9–12 周 | 8 h 内框架比较 → Provider → pgvector → 混合检索 → 问答 | 40 h；相对关键词基线报告，锁一个主框架 |
| 第 13–16 周 | LangGraph 确认恢复 → 工具契约 → 预算 → 故障演练 | 40 h；安全、恢复和副作用去重全过 |
| 第 17–20 周 | 导师复习、客户演练、成本改进与案例输出 | 40 h；完成需求澄清与交接演示 |
| 第 21–24 周 | 持续自用、迁移案例、作品集、薄弱能力补测 | 40 h；C01–C16 均有主练证据 |
| 后续 V2 | 邀请账号 → RLS → 配额 → 反馈 → 运营 → 试用 | 另估 60–100 h；按任务拆分重估，不挤占 V0 |

### 每周执行节奏

10 h 档：学习 2 h、实现 4 h、验证复盘 2 h、缓冲 2 h。20 h 档优先增加测试与实践深度，而非把两个迭代强行并行。每两周交付可运行版本，超出预算删可选增强，不删隔离、恢复和验收。

### 关键依赖

先规则和数据再 AI；先检索评估再代理检索；先审批与幂等再工具写入；先恢复与隔离再邀请用户。基础闭环未稳定时，暂停更换框架和增加多代理。

## 29 首批可直接建立的开发任务

| 任务与估时 | 实现内容 | 验收产物 |
| --- | --- | --- |
| DEV001 2 h | 建立仓库、Python/TS lint/test、锁文件与 ADR001 | 空应用启动、CI 最小检查 |
| DEV002 3 h | Compose PostgreSQL，Alembic 首迁移、独立应用角色 | 新卷迁移和重启持久化 |
| DEV003 3 h | User/Workspace/Goal/Task 模型与 RepositoryContext | 最小接口和跨空间负向测试 |
| DEV004 3 h | 初始化页面、鉴权、目标与任务表单 | 无模型完成初始化和任务保存 |
| DEV005 3 h | 依赖图、计划纯函数与确认事务 | 10 h 480 min 门槛、循环依赖、409 |
| DEV006 2 h | 首页下一任务、周计划列表与候选区域 | 前置未完成不推荐，承诺与候选分开 |

以上合计 16 h，对应前两周基础工作预算；剩余 4 h 用于环境和返工。若技术学习或安全配置耗时更长，顺延 DEV005/006，不削减其验收。此估时为拆分起点，不是交付承诺。

### 下一批任务

会话与任务验收 → 文件/证据版本 → 文本导入与关键词检索 → 周复盘 → 导出和恢复。每项按 0.5–3 h 再拆子任务，超过 4 h 必须拆分；不要直接把“实现知识库”作为一条开发任务。

### 推荐开发方式

逐个垂直切片：先表和领域规则，再应用命令、接口、页面与验收。允许 AI 辅助实现，但每次变更必须能解释数据流、失败路径与测试结果。不要先搭完整代理平台再寻找产品场景。

## 30 测试矩阵与版本放行

| 测试层 | 重点 | 放行要求 |
| --- | --- | --- |
| 单元 | 计划预算/拓扑、状态机、分钟、量表与权限策略 | 纯函数固定输入，可定位边界 |
| 数据库集成 | 事务、组合外键、版本锁、RLS、租约与预算竞争 | 真实 PostgreSQL，不能只用 SQLite 替代 |
| 检索评估 | 中文词项、向量、融合、引用和删除 | 冻结资料与模型配置，报告召回与失败 |
| AI 契约 | 结构错误、超时、未知引用、注入与限额 | mock 模型覆盖异常，少量真实模型冒烟 |
| 端到端 | 初始化到复盘、导出恢复、跨账号与审批重放 | 对应 PRD E2E01–10，各版本适用项明确 |
| 工程交付 | 新卷启动、迁移、旧版本兼容、回滚与备份 | 手册可复现，不依赖本人记忆 |

### V0 完成定义

规则闭环可用；业务表与附件可恢复；任务验收和证据版本可追踪；无模型仍能计划、查询原文和复盘；关键安全用例通过；本人实际用满一周并记录改进。模型不作为 V0 必需依赖。

### V1 完成定义

主框架确定且有 ADR；带引用问答、草稿确认、持久恢复、预算与工具限制通过；至少一次故障复盘；稳定使用 4 周。AgentScope 对比是选型证据，不要求长期部署。

### V2 放行定义

邀请码、身份恢复、停用删除、RLS 与全链路隔离、配额、HTTPS、日志与备份恢复通过；先 5 位受邀用户完成闭环再讨论扩展。性能与资源指标在真实试用规模实测，未测不宣称支持 20 并发。

## 31 FDE 能力证据与设计取舍

| 能力域 | 本系统内的训练任务 | 最终可展示产物 |
| --- | --- | --- |
| C01 C02 | 自用观察、访谈、范围与版本拆分 | 问题陈述、PRD、路线和变更记录 |
| C03 C04 | 数据库模型、文档处理、API、事务与 Job | ER 模型、接口契约、集成测试 |
| C05 C06 | 提示、模型选择、中文混合检索与引用 | 对照评估、失败归因与检索调试 |
| C07 C08 | 确认恢复、工具契约、前端交互 | 状态图、审批记录、可用演示 |
| C09 C10 | 冻结评估、CI、部署迁移与恢复 | 质量报告、Compose 和运行手册 |
| C11 C12 | 隔离、注入、外发、预算与性能 | 威胁模型、成本账本与压测报告 |
| C13 C14 | 用户演示、支持、故障注入与交接 | 客户演练、事故复盘、培训材料 |
| C15 C16 | 证据评级、周复盘、试用和价值验证 | 成长账本、案例与推广决策 |

### 需要保留的决策记录

ADR001 主编排框架；ADR002 PostgreSQL/pgvector 统一存储；ADR003 FastAPI 与前端选型；ADR004 持久 Job 与副作用幂等；ADR005 多用户隔离；ADR006 模型/嵌入与数据外发。每份注明约束、方案、选择、代价、验证和复议条件。

### 暂不做的基础设施

不引入 Kubernetes、Kafka、微服务拆分、全自动代码执行或多套向量数据库。若后续出现明确瓶颈，用数据决定是否引入，不把基础设施复杂度当成长进度。

### 实施顺序结论

先把自己的学习计划、任务证据和复盘做成真正可用的产品；随后用可评估的 RAG 与受控代理增强；最后以多用户真实反馈验证持续价值。框架只是其中一个可替换组件，FDE 能力体现在完整交付与取舍证据。

## 32 官方资料与岗位来源

以下为本设计实际查阅来源，核查日期 2026 年 10 月 27 日。招聘页面未统一显示发布日期，不能将抓取日期当发布时间。AgentScope latest 文档可能重定向到 dev 版本；实施时以锁定 release 对应文档与实际包为准。

[S1 AgentScope 官方仓库与更新](https://github.com/agentscope-ai/agentscope)

[S2 AgentScope 官方发布记录](https://github.com/agentscope-ai/agentscope/releases)

[S3 AgentScope SOP 文档 所读为开发版](https://docs.agentscope.io/en/versions/2.0.11dev/building-blocks/sop)

[S4 AgentScope Service 架构 所读为开发版](https://docs.agentscope.io/en/versions/2.0.12dev/deploy/agent-service)

[S5 LangGraph Persistence](https://docs.langchain.com/oss/python/langgraph/persistence)

[S6 LangGraph Interrupts](https://docs.langchain.com/oss/python/langgraph/interrupts)

[S7 RAGFlow v0.22.0 Python 清单](https://github.com/infiniflow/ragflow/blob/v0.22.0/pyproject.toml)

[S8 RAGFlow v0.22.0 前端清单](https://github.com/infiniflow/ragflow/blob/v0.22.0/web/package.json)

[S9 Redapt Agentic AI FDE](https://job-boards.greenhouse.io/redapt/jobs/5396488008)

[S10 gravity9 Forward Deployed AI Engineer](https://gravity9.recruitee.com/o/forward-deployed-ai-engineer/c/new)

[S11 FabriXAI Forward-Deployed Engineer](https://www.fabrixai.com/careers/forward-deployed-engineer)

[S12 decact 官方招聘](https://decact.com/careers/)

[S13 RAGFlow v0.22.0 基础部署](https://github.com/infiniflow/ragflow/blob/v0.22.0/docker/docker-compose-base.yml)

[S14 PostgreSQL Row Security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)

[S15 SQLAlchemy Version Counter](https://docs.sqlalchemy.org/en/20/orm/versioning.html)

[S16 pgvector 官方仓库](https://github.com/pgvector/pgvector)

### 来源与方案的区分

来源支持框架能力、参考项目依赖与岗位描述；具体系统架构、工时、数据表、阈值、框架取舍和实施顺序由本设计提出，不是引用来源的结论。本文件没有复制 RAGFlow 或其他框架的业务实现。
