# Embedding之前：AI基础阶段实现与学习笔记

本次范围：模型调用、任务拆解、草稿持久化、历史恢复、确认关联、调用账本、预算、Prompt追踪、基础评估与回归。
不包含Embedding、向量检索、RAG、Agent工具调用、周计划/复盘/评级建议；这些仍是后续阶段。

## 1. 用户使用顺序
1. 启动API、前端和worker，连接个人空间，进入“AI拆解”。
2. 填写目标、基础、每周小时、计划周数，并勾选本次输入外发同意。
3. 提交后立即返回运行ID，后台生成；页面轮询运行状态。
4. 生成成功后，编辑标题/耗时/验收标准、勾选任务、选择归属目标。
5. 点击“保存草稿”后可刷新恢复；未保存的本地修改不会自动保存。
6. 点击确认创建：先保存当前选中任务，再通过版本校验创建正式任务。
7. 确认结果永久关联运行；刷新后仍显示创建数量及任务ID，不能再次确认同一草稿。
8. 生成失败可查看分类原因；结果未知时先查供应商账单，再登记核对的Token和依据。

身份凭据仍只在内存，刷新后需要重新连接；这不影响数据库历史。URL中的run参数恢复当前查看的记录。

## 2. 数据流和事务边界
浏览器 → API鉴权/校验 → 空间锁 → 幂等检查/预算预留 → ai_runs排队记录 → 提交事务。
Worker领取queued记录 → 提交running状态/随机令牌 → 在事务外调用模型 → 新事务核对令牌 → 保存结果/用量/失败状态。
浏览器轮询 → 编辑并保存草稿（expected_version） → 确认（空间锁） → 正式任务和确认记录同事务提交。
HTTP断开、浏览器关闭不会丢失已提交的队列记录；模型调用不占用长数据库事务。

## 3. 文件职责
| 文件 | 职责 |
| --- | --- |
| backend/app/models/ai.py | 原确认表 + 新AIRun表；保存输入、Prompt快照、运行状态、结果、编辑草稿、确认关联、用量和预算 |
| backend/app/schemas/ai.py | 生成输入、外发同意、请求ID、周期、编辑版本、确认关联、人工用量核对 |
| backend/app/services/ai_breakdown.py | 供应商协议适配、配置、Prompt版本/哈希、统一输出结构、纯质量规则 |
| backend/app/services/ai_runs.py | 入队幂等、空间预算、worker、结算、取消、草稿编辑、人工核对 |
| backend/app/services/ai_drafts.py | 复用TaskService批量创建；关联持久化草稿；防重复确认 |
| backend/app/routers/ai.py | 生成/历史/详情/草稿/确认/取消/预算/核对HTTP入口 |
| backend/app/worker.py | 每轮各尝试处理一个知识作业和一个AI运行 |
| backend/migrations/versions/b27d3eaf5202_persist_ai_runs.py | 冻结的PostgreSQL建表DDL和索引，不导入未来可变模型 |
| web/src/pages/ai-breakdown.tsx | 生成表单、轮询、历史分页、深链接、编辑保存、确认、用量与核对界面 |
| backend/scripts/evaluate_ai_breakdown.py | 固定用例、重复运行、同输入集报告对比；走相同账本/预算 |
| backend/scripts/try_ai_breakdown.py | 终端交互体验，复用账本；不再绕过预算 |
| backend/evaluations/goal_breakdown_cases.json | 固定输入集，增加明确weeks字段 |
| backend/tests/test_ai_runs.py | 协议Mock、历史与权限、版本、并发预算、失败/未知、人工核对等回归 |
| web/tests/e2e/ai-history.spec.ts | 受控API下的编辑保存、刷新恢复、确认后防重复页面测试 |
| backend/.env.example / deploy/compose.v0.yaml | 本机与容器AI环境配置示例 |
| backend/pyproject.toml | pytest仅收集tests目录，避免遍历运行产物 |

## 4. 状态机
queued → running → ready → confirmed。
running也可能进入failed（明确失败）或unknown（超时、中断、结果不确定）。
queued可以取消，进入cancelled；running不提供假取消，以免误以为供应商已停止计费。
运行中断超过5分钟由后续worker轮询标记unknown，不自动重新调用供应商。
令牌核验防止过期worker迟到后覆盖结果。未知运行人工核对后记为failed，不假装恢复了丢失的生成结果。
新一轮生成必须明确点击页面按钮，以新request_id创建新运行。

## 5. 两种版本、两种幂等
- Prompt版本：例如goal-breakdown-v2，配合完整Prompt文本和SHA256定位生成条件。
- 行version：控制两页同时编辑，旧版本返回409，不静默覆盖。
- 生成幂等：空间 + request_id；相同输入返回原运行，内容不同返回409。
- 确认幂等：原确认表记录请求内容哈希和任务ID；AIRun状态还阻止换请求ID重复确认。
- 前端sessionStorage只保存生成请求ID和输入摘要，不保存输入正文或密钥。
- 保存草稿只保留勾选任务，这是显式的筛选操作；原始模型result另行保留。
- 旧确认接口仍允许不带run_id的手工草稿请求，以兼容已有调用；新页面始终绑定run_id和expected_version。

## 6. 预算与费用的准确含义
按空间、UTC日统计。锁空间后检查并预留，避免并发请求同时穿透额度。
AI_DAILY_CALL_LIMIT默认20，表示当天分配的生成运行数，失败/取消也计入次数以控制请求频率。
AI_DAILY_TOKEN_LIMIT默认200000；入队使用UTF-8字节数 + 协议余量 + 最大输出量作保守估计。
这不是供应商精确tokenizer，也不是供应商硬计费上限。实际usage返回后用实际Token结算；
若供应商报告超预留，账本如实记录，后续请求被预算检查拦截；未知用量继续占预留。
AI_MAX_OUTPUT_TOKENS默认3000，通过请求max_tokens限制单次输出（依赖兼容服务遵守该参数）。
估算费用 = (输入Token×输入每百万单价 + 输出Token×输出每百万单价) / 1000000。
未配置单价或没有usage时显示未知，不显示成免费。
可选AI_DAILY_COST_LIMIT：启用前必须配置两种单价；按保守预留和估算结算限制后续调用。
已有当天调用缺少价格或币种不同则拒绝新费用预算请求，避免错误相加。
缓存折扣、供应商账单调整、不同计价规则不由此自动核验；费用仍以供应商账单为准。
人工核对记录操作者、时间、Token及依据，不能重写已有明确usage。

## 7. 输出质量规则
生成、保存共用SelectedTaskDraft：标题最多100字，正整数耗时，验收标准1～5条、每条非空且最多500字。
计划总分钟数 <= weekly_hours × 60 × weeks；明确周期字段优先于目标自然语言。
标题忽略大小写后不能完全重复。说明不允许“数字+分钟/小时/天/周”的具体时间承诺，
总耗时由结构化数据计算展示，避免报告曾出现的说明与任务合计矛盾。
该检查不理解所有自然语言表达，语义重复、难度、验收可行性仍需人工评价。

## 8. 配置和运行
保留backend/.env已有配置；AI密钥只由API/worker读取，不放前端。
AI_BASE_URL、AI_MODEL、AI_API_KEY为必填；示例见backend/.env.example。
可选预算和单价配置同示例，价格必须与当前模型及币种对应，不提供未经核实的默认价格。

在backend目录：
```powershell
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```
另开终端在backend目录：
```powershell
uv run python -m app.worker
```
前端web目录执行 `pnpm dev`，使用终端实际显示的地址。
新版本生成接口返回202运行记录，不再同步返回任务列表；页面已经同步更新。
如果只启动API，没有worker，运行会一直queued，可取消排队。
容器方式需要重建API/worker/web，并通过部署环境文件传入AI配置；没有替你重启现有容器。

## 9. 评估和报告
```powershell
# 真实调用一次；LOCAL_USER_ID必须已配置，多个空间时加 --workspace 实际UUID
uv run python -m scripts.evaluate_ai_breakdown --case fastapi_beginner
# 每个用例重复3次；4用例共12次真实调用，受应用预算控制
uv run python -m scripts.evaluate_ai_breakdown --repeat 3
# 输入集哈希、用例列表、重复次数一致时才输出可比较的通过率差
uv run python -m scripts.evaluate_ai_breakdown --compare var/ai-evaluations/旧报告.json
```
报告包含每次运行ID、模型、Prompt指纹、Token、估算费用、结构/预算/重复规则、耗时及人工评价空位。
重复评估统计每个用例是否全部通过规则，不代表多次语义完全一致；不以4个用例100%通过声称模型可靠。
错误与服务不可用也会使通过率下降；结合run_status和error区别输出质量与可用性。
原有报告保留，不篡改历史输入/结果；新旧用例增加weeks后哈希改变，比较脚本会提示不可直接比较。

## 10. 验证方式
后端pytest默认tests目录，固定Mock响应不访问真实模型，已有CI会自动执行新增测试。
数据库测试必须显式设置独立TEST_DB_NAME（以_test结尾，不使用开发库）。
前端pnpm typecheck、pnpm build、pnpm exec playwright test。
浏览器测试使用受控API，数据库事务/并发由真实PostgreSQL后端测试覆盖。
本次未付费调用真实供应商；上线前可本人执行一个固定评估检查当前供应商兼容性。

## 11. 备份和当前边界
现有离线数据库全备份覆盖新增表，表计数来自Base.metadata；停止API/worker后执行原备份流程。
本次没有重做一次完整的离线备份恢复演练，不能据此声称已验证新增运行数据的恢复演练。
断线恢复依靠数据库运行历史，前端不缓存私有正文；应用重启后queued继续，running过期转unknown。
没有SSE流式输出、自动模型切换、Agent、Embedding或RAG。
未自动保存的编辑不承诺刷新恢复；页面提示并提供保存草稿。
日限额使用UTC日，不跟随个人时区变更；并发费用预算不是供应商扣费承诺。


## 12. 本次验证记录（2026-11-02）
- 开发数据库已迁移至 b27d3eaf5202；alembic check 未发现待生成差异。
- 独立PostgreSQL测试库：69项后端测试通过，含并发预算预留、权限、版本冲突、确认重放、回滚及超时不重试。
- 前端TypeScript检查与生产构建通过。
- Playwright受控API页面回归4项通过，包含AI保存、刷新恢复、确认后不重复创建。
- Ruff检查与格式检查通过。顺带整理main.py、models/__init__.py导入顺序、test_v0.py格式；
  workflow.spec.ts只将禁用按钮定位兼容loading图标前缀，不改变业务逻辑。
- 未进行真实付费模型调用；未执行新增运行数据的完整离线恢复演练。
- 仍有一条已有Starlette/httpx测试客户端弃用警告，不影响本次通过结果。
