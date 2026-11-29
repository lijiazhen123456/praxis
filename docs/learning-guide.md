# 项目学习指南

[系统架构](system-architecture.md) · [业务功能](business-design.md) · [后续扩展](extension-roadmap.md)

## 启动与调试

按 README 创建环境配置、启动 PostgreSQL、执行迁移并生成本机身份。完整 Docker 服务启动后，从网页进入个人设置，填写学习方向、时区及每周可用时间。导入一份 Markdown 并检索正文，可同时检验 Web 同源代理、数据库、对象存储和后台作业。 [首次启动](../README.md#安装部署与首次启动)

开发时可在根目录仅启动 PostgreSQL，然后分别打开 `backend`、`backend` 和 `web` 三个终端。已有完整 Docker 服务时检查 8090 端口占用。

```powershell
# backend · API
uv sync --locked
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8090

# backend · 本机 Worker，使用同一环境和对象目录
uv run python -m app.worker

# web · 前端
pnpm install --frozen-lockfile
pnpm dev
```

Umi 将 `/api` 代理到 8090。模型、模型加密密钥和 Embedding 的配置见 README。扫描 PDF、旧 DOC 的本机解析依赖 Tesseract、Poppler 或 antiword，Docker 后端已包含相应工具。 [模型配置](../README.md#4-配置模型可选)

## 第一条学习链路

| 练习 | 操作 | 核对结果 |
| --- | --- | --- |
| 今日与周计划 | 保存个人可用时间，查看今日待办，按日期填写总结。 | 刷新后恢复同一天记录。新建的周计划草稿在确认前不改执行视图。 |
| 考试备战 | 新建目标并做自评，上传一份资料。先阅读一章，再做练习与模拟，把一道错题对应到考点。 | 能找回来源、记忆卡及薄弱项。资料学习模式可以独立验证导入和阅读。 |
| 岗位成长 | 导入一段职位说明，添加一项技能，例如「用测试验证 API 行为」，给它安排实践任务和验收证据。 | 更新草稿可审阅，同一技能有知识、任务和练习三个入口。 |
| 英语学习 | 按场景完成首轮自测，把一个错项加入复习后再测一次。选一段自备音频和字幕，摘出一个生词。 | 题目随薄弱主题和已答历史变化，复习结果可回查。上传音频的本机重听与文字进度可分别核对。 |
| 知识库 | 上传 [预算规则样例](../backend/tests/fixtures/v0-notes.md)，等待可检索，搜索 `480`。选择原文片段打开问答，保留一句有用答案。 | 搜索结果带版本和定位，归档可从选定位置重新找到。接入模型后再验问答和用量。 |
| 模块构建 | 提出「项目交付日志，包含日期记录、发布清单和演示链接」。提交后看轨迹和验收，再启用。 | 模块可以保存记录、停用和启用。尝试发布第二版后回滚，核对发布指针和记录。 |

发布通过的模块会出现在今日的「模块进度」和各页面的「系统扩展」侧栏，也可用页面搜索找名称。点击直接进入模块运行页，已有记录可继续使用。在构建器停用或删除后入口消失，重新启用后恢复。登录页展示内置模块和自定义扩展能力，个人扩展名称在登录后读取。

本地验证在 web 目录执行 pnpm build，再执行 pnpm exec playwright test workflow.spec.ts -g "模块构建器显示|账号首页在窄屏"。观察未发布草案不出现在全局目录，发布后能从今日进入，停用后导航消失，重新启用恢复。

## 知识库与 AI 工程实验

**解析和版本。** 在知识库上传含标题与表格的文件，核对页码、行号和表头。上传一个解析失败的候选版本，确认旧文仍可查。再上传有效版本，比较关键词搜到的内容。技术问题可追问「原文修订和索引版本为什么分开」。 [解析测试](../backend/tests/test_pdf_evidence.py) · [版本测试](../backend/tests/test_workspace_access.py)

**向量、RRF 与引用。** 准备一组已标注的查询，固定语料、有效版本和 K，分别运行关键词、向量与混合检索。记录 Recall@K、MRR 和 P95。RRF 将不同来源的名次转成倒数贡献，一个片段被两路命中时得分相加。再抽查回答是否能由引用支持，以及替换原文后历史引用是否提示失效。 [评估脚本](../backend/scripts/evaluate_search.py) · [HNSW 对照](../backend/scripts/benchmark_vector_search.py) · [手工评估样例](../backend/tests/fixtures/v0-evaluation.json)

**工具和有界执行。** 在已确认的备考计划运行「7 天冲刺 Agent」，对照单步工具、动态工具和多角色模式。记录模型调用数、工具步数、耗时、Token 和建议任务总时长。模块构建可用越界需求观察结构校验与拒绝发布。技术问题可追问「如何让 Agent 有选择空间，同时保证权限、预算和写入版本」。 [冲刺 Agent 测试](../backend/tests/test_exam_agent.py) · [模块构建测试](../backend/tests/test_module_builder.py)

**工作流恢复。** 在独立库模拟证据不足、补检和中断，检查 LangGraph 检查点和 AIRun 租约。对比手工重试的影响，区分已知失败与外部结果未知。真实模型实验记录供应商、模型配置版本、用量和结果，实验先从公开或合成资料开始。 [工作流测试](../backend/tests/test_knowledge_workflow.py) · [运行恢复测试](../backend/tests/test_ai_runs.py)

## 团队与资料权限验证

1. 用一个测试账号创建团队，用另一个邮箱账号接受只读邀请。
2. 用只读账号尝试阅读、下载和关键词检索，再尝试上传，核对读写结果。
3. 将其切为编辑成员，测试跨空间复制和重复提交。目标空间应只有一份相同内容的副本。
4. 在隔离测试空间验证原件删除后副本仍可读取，历史版本回退可重新索引。

流程可与 [真实数据库权限测试](../backend/tests/test_workspace_access.py) 对照。完整 1 GB 文件、复杂 OCR 和长期复习效果依各自专项验收。

## 测试与回归

GitHub 远端为 `lijiazhen123456/praxis`，本地 `master` 跟踪 `github/master`。在仓库根目录运行 `git ls-remote github` 可核对远端提交，再到仓库 Actions 查看该提交的工作流结果，首轮 CI 待确认。锁文件使用阿里云 PyPI 镜像。在仓库根目录运行 `uv lock --check --offline --no-cache --default-index https://mirrors.aliyun.com/pypi/simple/ --directory backend`，本次离线校验通过。

本机直连 `github.com:443` 会被解析到 `198.51.44.x` 一类无效地址并超时，只能经本机 Clash Verge 的混合端口 7897 访问。仓库已写入仅对 GitHub 生效的本地代理，不影响 Gitee 直连：

```powershell
git config --local "http.https://github.com/.proxy" "http://127.0.0.1:7897"
```

该配置保存在 `.git/config`，不进入版本库。代理端口变化或 Clash 未启动时，push 会重现 `Failed to connect to github.com port 443`。首次推送已完成 Git Credential Manager 授权，日常双推为 `git push github master` 与 `git push origin master`。

后端回归需要独立 PostgreSQL 测试库。用 `prepare_test_database` 脚本创建或核对测试库与测试角色，随后让测试进程使用该角色及对应密码。后端测试通过 `TEST_DB_NAME` 指定测试库，应用日常使用的 `DB_NAME` 仍指向开发库。数据库准备的权限要求见 [准备脚本](../backend/scripts/prepare_test_database.py) 和 [CI](../.github/workflows/ci.yml)。

```powershell
# backend
uv run python -m scripts.prepare_test_database praxis_test --role praxis_test_app
$env:TEST_DB_NAME = 'praxis_test'
uv run ruff check app scripts tests
uv run pytest -q
```

前端测试分为模拟 API 与真实链路。真实测试使用独立 `praxis_e2e_test` 库和对象目录，先为该库配置应用角色和迁移权限，再运行 Alembic，确保测试过程与日常数据隔离。

```powershell
# web
pnpm typecheck
pnpm build
pnpm exec playwright install chromium
pnpm exec playwright test
pnpm exec playwright test -c playwright.live.config.ts
```

日常可先跑专项，例如 `uv run pytest tests/test_workspace_access.py tests/test_knowledge_workflow.py -q`。浏览器真实链路见 [验收用例](../web/tests/live/v0.spec.ts)。用当前运行证据区分模拟、真实服务和人工长期验收。

## 备份与恢复演练

维护窗口内停止 Web、API、Worker、Beat 和本机写入进程，保持 PostgreSQL 及正在使用的对象存储运行。下面的命令在 `backend` 执行，备份目录、恢复库和恢复目录每次选用新名称。

```powershell
uv run python -m scripts.backup create var/backups/first-backup --maintenance-confirmed
uv run python -m scripts.backup verify var/backups/first-backup
uv run python -m scripts.backup restore var/backups/first-backup --database praxis_personal_restore_test --objects var/personal-restored-objects
```

核对数据库迁移、行数、对象哈希和删除记录重放。恢复命令只创建指定的测试库与新目录。正式切换需另行配置数据库和原文位置，并保管原有环境密钥。也可用独立库运行 `uv run python -m scripts.verify_restore`。 [备份代码](../backend/scripts/backup.py)

## 常见问题

| 现象 | 检查方法 |
| --- | --- |
| 登录失败 | 先访问 `/api/health/ready`。核对当前环境是否已迁移、应用角色可访问、生成的运行配置是否与本机凭据一致。 |
| 上传后一直排队 | 查看知识库处理状态，检查 Worker、Beat、Redis 和容器日志。识别失败时用同格式的小样本复查编码与 OCR。 |
| 暂无语义结果 | 核对 Embedding 模型及维度，确认当前资料版本有完整向量。可先试关键词检索。 |
| 版本回退后找不到向量 | 文本索引随原文重新激活，向量需要授权生成或续跑。 |
| 模型输出截断或缺引用 | 查看对应运行的错误和用量。缩小输入范围或核对引文。结果未知的计费请求先核对账单。 |
| 需要跨设备调试数据库 | 保持 PostgreSQL 绑定回环。具备宿主 SSH 权限时，可用 `ssh -N -L 127.0.0.1:15432:127.0.0.1:5432 account@praxis-host`，再从开发设备连接本地 15432。 |

## 维护记录

界面使用「日迹点 · Praxis」。验收时打开首页核对中英浏览器标题与「登录 日迹点」，登录后核对侧栏，再将一条问答归档并核对正文来源。自动回归在 web 目录运行 pnpm exec playwright test workflow.spec.ts -g "账号首页在窄屏"。

2026-11-27，将历史技术笔记的入门步骤、业务实践、评估与复验整理至本指南。四份正式文档与两份 README 共同作为当前入口。已核对文档路径、标题锚点、双语启动命令和样例位置。历史运行结果和待验收项见 [后续扩展](extension-roadmap.md)。

2026-11-27，登录入口只保留邮箱 + 密码（本机访问凭据入口下线）。验证方式：`cd web` 后 `pnpm exec tsc --noEmit`、`pnpm build`，再 `pnpm exec playwright test tests/e2e/workflow.spec.ts -g "账号首页在窄屏"`（注册/登录两种模式通过）；`tests/e2e/missions.spec.ts` 15 项、workflow/learning-loop/recruitment-study 合计 31 项通过。测试侧同步把 `tests/e2e/sessionHelper.ts` 的 `connectLocally` 改为账号登录，并在各 spec 的 mock 中放行 `/auth/login` 与 `/auth/register`；真实链路 `tests/live/v0.spec.ts` 改为临时邮箱注册。若需要绕过页面直接联调，后端仍支持环境变量里的本机凭据（`LOCAL_ACCESS_TOKEN`），但不再出现在界面。

2026-11-29，智能问答抽屉可拖拽调宽，输出上限提升到 8000。抽屉左边缘有拖拽条（`role="separator"`，键盘 ←/→ 每次 40px），宽度写入 `localStorage` 的 `praxis.chat.drawerWidth`，范围 380–（视口-32）px，窄屏隐藏拖拽条。输出上限由 `AI_MAX_OUTPUT_TOKENS` 控制：此前 `deploy/.env.runtime` 为 3000，现改为 8000，`deploy/compose.v0.yaml` 的默认值同步为 8000；修改后需 `up -d api worker` 重建容器才生效。截断提示改为“回复达到输出长度上限（后端 AI_MAX_OUTPUT_TOKENS），可回复「继续」接着写”。复跑：`cd web` 后 `pnpm exec tsc --noEmit`、`pnpm build`；用浏览器在任意页面打开「智能问答」拖动左边缘，再提一个长回答的问题核对不再轻易截断。
