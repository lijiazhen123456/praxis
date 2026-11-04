> 更新：2026-11-04已接入pgvector，下文为第一阶段历史设计；当前实现见[pgvector接入逻辑与学习说明](pgvector接入逻辑与学习说明.md)。

# Embedding第一阶段：逻辑说明与学习笔记

## 1. 本阶段解决什么问题

将知识库中已经解析成功的TXT/Markdown片段转换为模型向量，并保存模型配置、资料版本和来源片段ID。用户在知识库点击“向量化”，明确同意正文外发后提交后台作业；点击“向量状态”查看最近50次记录。

这一步是向量检索的数据准备，不会改变原来的关键词搜索，也不会生成问答答案。

### 实施取舍

当前数据库使用普通PostgreSQL镜像，尚未安装pgvector扩展。本阶段向量暂存在embedding_runs.vectors（JSONB），以便先验证供应商协议、来源映射、后台执行与删除一致性，不替换数据库镜像。它不是高效向量检索表，不应直接用于全库相似度扫描。下一阶段再引入pgvector、按配置分离索引并实现混合检索。这是相对于总体技术设计的分阶段落地决定。

## 2. 数据流与事务

1. 上传资料 → 原有ingest作业 → 按行分块 → document.status=ready。
2. 用户确认外发 → POST /v1/workspaces/{workspace_id}/documents/{document_id}/embeddings。
3. API校验同意、空间权限、配置、资料状态与大小；锁空间后检查重复作业和UTC日次数上限，持久化queued。
4. worker使用FOR UPDATE SKIP LOCKED领取一条作业，读取当前片段与ID，提交running状态。
5. 在数据库事务外调用兼容接口POST {EMBEDDING_BASE_URL}/embeddings，不跟随重定向，不自动重试。
6. 校验片段数量、返回index唯一且完整、向量维度、有限数值与非零向量。按index重排，避免供应商乱序导致来源错配。
7. 新事务锁定作业与资料，重新检查版本和删除状态，匹配才保存ready与向量；否则丢弃结果。

HTTP返回202只表示入队，不表示向量化完成。外部调用不放在数据库长事务中，避免网络等待占住行锁。

## 3. 核心文件

| 文件 | 职责 |
| --- | --- |
| backend/app/models/embedding.py | 作业、配置快照、向量与usage数据模型 |
| backend/app/services/embeddings.py | 外发同意、去重、次数限制、领取、供应商适配及响应校验 |
| backend/app/routers/knowledge.py | POST提交和GET作业历史接口 |
| backend/app/worker.py | 每轮处理知识作业、任务拆解和Embedding作业 |
| backend/app/services/knowledge.py | 删除时立即清空关联向量并阻止在途结果重新激活 |
| backend/migrations/versions/c38e4fb06303_embedding_runs.py | 冻结DDL，迁移不依赖未来ORM模型 |
| web/src/pages/knowledge.tsx | 外发确认、提交及状态查看入口 |
| backend/tests/test_embeddings.py | 响应校验、空间隔离、去重、删除与worker落库测试 |

## 4. 配置身份与幂等

配置快照包含base_url、model、dimensions和revision，不包含密钥。相同空间、资料、资料版本、配置中已有queued/running/ready记录时，重复点击返回原记录。空间行锁保证并发提交串行检查。

revision用于区分供应商同名模型发生变化的情况；模型或revision改变会创建新作业。不能把不同模型或维度的向量混合计算距离。dimensions只校验实际输出，不强迫供应商支持降维，也不截断向量。

failed/unknown允许用户明确再次提交；这可能再次计费。返回未知状态时应先核对供应商账单。

## 5. 失败、恢复与删除

状态主路径：queued → running → ready。

- 网络中断/超时进入unknown；超过5分钟的running由后续worker轮询置unknown，不自动重发。
- 配置变化、HTTP错误或无效响应进入failed。failed也可能已经产生供应商费用，不能理解为免费。
- 资料删除时清空所有对应作业的vectors，状态置deleted；历史配置和usage保留用于追踪。
- 在途worker保存前重新检查状态，因此不会覆盖deleted或过期unknown记录。
- 资料版本变化时结果丢弃；原始资料和分块是可重建索引的依据。
- 不记录供应商原始错误正文，避免错误消息泄露密钥或资料。

## 6. 运行步骤

在backend/.env中配置，示例见backend/.env.example：

```dotenv
EMBEDDING_BASE_URL=https://your-provider.example/v1
EMBEDDING_API_KEY=自行填写
EMBEDDING_MODEL=供应商实际模型名
EMBEDDING_DIMENSIONS=模型实际输出维度
EMBEDDING_REVISION=1
EMBEDDING_DAILY_CALL_LIMIT=20
```

在backend目录使用已有Python环境：

```powershell
.venv/Scripts/python.exe -m alembic upgrade head
.venv/Scripts/python.exe -m uvicorn app.main:app --reload
# 另开终端
.venv/Scripts/python.exe -m app.worker
```

前端启动后进入知识库，上传UTF-8资料，等待可检索，再确认向量化。配置缺失会返回可读提示。状态按钮是手动刷新，不会自动轮询向量作业。容器部署需把同名变量传给API/worker，deploy/compose.v0.yaml已加入映射；修改后重建服务。

## 7. 成本与范围限制

- 独立Embedding次数限制：每空间UTC日默认20次，新作业无论最终成功与否均占次数；重复返回原作业不重复占次数。
- 单作业最多64片段、总计60000字符；超过时明确拒绝，不默默只处理前半部分。
- 保存供应商返回的usage；没有返回时保持未知，不编造Token或费用。
- 此次数限制不等于Token或金额硬预算，也不与任务拆解的AI运行预算合并。供应商输入长度限制可能更严格，后续按选定模型加入tokenizer与批量分段。
- 当前没有pgvector、相似度搜索、混合召回、问答、自动重试、向量作业取消、单独的金额结算或管理删除入口。

## 8. 学习重点

1. Embedding把文本转换为数值表示，不是生成答案；存向量和做检索是两个开发阶段。
2. chunk_id用于回到原文；只保存向量会丢失解释与引用依据。
3. 配置快照描述生成条件，数据库资料版本描述输入内容，两者都必须校验。
4. 数据库锁保护短事务，不能阻止供应商已发生的计费；未知结果必须独立表达。
5. JSONB适合先验证结构；pgvector适合后续距离计算和索引，两者用途不同。
6. 公开API不返回向量正文；返回vector_count、状态、配置和usage即可支持用户判断进度。

## 9. 验证方式

```powershell
# backend目录；必须用独立测试库，不能指向开发库
$env:TEST_DB_NAME='praxis_test'
.venv/Scripts/python.exe -m pytest tests/test_embeddings.py -q
```

单元测试不调用真实模型。数据库测试通过Mock供应商验证落库；仍需使用本人配置的供应商手工运行一份短资料，验证其协议与实际维度。本阶段未执行付费调用，未替用户迁移开发数据库或重启服务。

### 本次验证记录（2026-11-03）

- 独立PostgreSQL测试库完整后端回归：79项通过，其中新增Embedding测试10项。
- 前端TypeScript检查通过；新增及修改后端模块Ruff检查通过。
- Alembic仅有一个head：c38e4fb06303；测试库已验证迁移，开发库未迁移。
- 恢复删除名单重放时同步清空向量，防止恢复旧备份后保留已删资料的向量；兼容不存在embedding_runs表的旧备份。
- 未执行真实供应商调用、浏览器端到端验证或本次新增数据完整恢复演练。

## 2026-11-04：配置缺失导致的失败排查

现象：页面显示failed、0片段、配置或供应商响应无效。排查发现backend/.env包含Embedding密钥，但Docker worker环境未加载该文件，因此没有收到EMBEDDING_API_KEY。此类失败发生在供应商调用之前，不是pgvector表创建失败。

部署时需显式包含backend/.env作为Compose变量来源：

```powershell
docker compose --env-file .env --env-file backend/.env --env-file deploy/.env.runtime -f compose.yaml -f deploy/compose.v0.yaml up -d --build api worker
```

.env文件不是修改后自动同步到容器；更新配置后需要重新创建API与worker，单纯restart不会重新注入环境。

错误诊断现区分：worker配置缺失、提交后配置改变、供应商HTTP状态、无效JSON、返回数量/索引不符和向量维度不匹配。不显示供应商原始错误正文，避免泄露资料或密钥。即使向量校验失败，也保留已返回的usage。

历史失败记录不改写，不自动重试；配置修复后需用户明确再次点击向量化。0片段表示没有有效向量成功落库，不表示原始资料没有分块。

## 31片段请求HTTP 400：分批修复

实际作业有31个片段，原代码一次发送全部input。qwen3.7-text-embedding-flash官方同步接口单次最多20条，text-embedding-v3/v4为10条。本次改成每次最多10条，因此31片段拆为10+10+10+1，全部成功后在同一事务激活31个向量。

每批index从0开始，先在批次内校验重排，再按原始chunk_id顺序合并。保存各批供应商usage；中途失败停止后续请求，不自动重试，也不激活部分向量；已成功批次可能产生费用。每批前更新运行心跳并核验状态，避免较长的分批任务被误判为中断。

本地运行需要Ctrl+C停止worker，再执行uv run python -m app.worker；API使用--reload会自动加载修改。没有自动重启或切换用户的本地/Docker运行方式。

官方限制来源：https://help.aliyun.com/en/model-studio/text-embedding-synchronous-api

注意：当前配置使用的maas.qianwenaiapi.com不是上述阿里云官方文档列出的域名，第三方网关可能另有限制。本次未发送真实请求，无法用现有通用HTTP 400日志排除网关模型映射或其他参数问题。
