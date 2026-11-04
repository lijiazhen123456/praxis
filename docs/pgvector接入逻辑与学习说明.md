# pgvector接入：复用PostgreSQL的实现与学习说明

## 1. 结果与架构

本阶段将现有PostgreSQL 17容器切换为固定版本pgvector/pgvector:0.8.7-pg17-trixie，继续使用postgres_data数据卷。数据库、业务账号、端口和SQLAlchemy连接方式沿用原配置；新增public.vector扩展及app.chunk_embeddings表。

Embedding供应商负责把文字转成向量，pgvector负责存储向量和计算距离。两者不是同一个服务。

```text
资料 → 分块 → Embedding worker → 供应商接口
                                  ↓
                    同一数据库中的chunk_embeddings
                                  ↓
                  余弦距离排序 → 带定位的原文片段
```

## 2. 数据结构与一致性

- embedding_runs保留作业状态、模型配置、usage以及历史JSONB结果，以兼容既有调用与回退。
- chunk_embeddings为检索表，每行包含workspace_id、document_id、chunk_id、run_id和原生vector字段。
- 向量字段使用不固定维度的vector；不同配置必须分开检索，维度限制为1至8192。
- 组合外键(workspace_id, document_id, chunk_id)约束片段归属；同一run和chunk只允许一条记录。
- worker在最终事务中同时保存向量表与ready状态，不会出现ready已可见但向量尚未提交的中间状态。
- 删除资料立即删除关联向量；删除chunk时数据库外键ON DELETE CASCADE也会清理向量。
- 恢复旧备份时重放删除名单会删除chunk，级联同步清理向量。

历史JSONB和pgvector暂时双写，优点是可追踪与回退，代价是存储重复。后续确认稳定后再单独规划去除冗余，不能直接删掉已有历史结果。

## 3. 数据库迁移

新迁移：d49f50c17404，上一版本为c38e4fb06303。

迁移由具备权限的管理员账号执行：创建vector扩展、为chunks增加组合唯一约束、创建向量表和空间索引，再从历史ready作业回填当前有效资料的向量。不重新调用模型。

已删除资料、旧资料版本和非ready作业不会进入有效检索表。回退迁移只删除新表与新增约束，保留vector扩展，避免影响其他应用。

更换镜像必须保持PostgreSQL主版本一致。本次仍是17。不要使用docker compose down -v，该命令会删除数据卷。

## 4. 检索接口

POST /api/v1/workspaces/{workspace_id}/search/vector（部署经前端代理时）；直接访问后端则按现有路由前缀使用/v1/workspaces/{workspace_id}/search/vector。

请求示例：

```json
{"vector": [1.0, 0.0], "limit": 10}
```

示例仅适用于当前模型确实为2维的测试环境。实际向量必须由与资料相同的模型、供应商、revision及维度产生。

接口使用当前EMBEDDING配置过滤候选，并校验有限数值、非零向量和维度；不接收客户端指定其他空间或模型配置。结果包含原文、标题、资料版本、locator和distance。余弦距离越小越相似，不应把距离直接当成准确率。

SQL同时过滤：空间、ready作业、完整模型配置、未删除资料、当前资料版本。CASE保护距离计算，避免数据库优化器先计算不同维度向量导致报错。

本阶段提供底层向量检索API，不会对搜索文字自动调用模型；关键词搜索仍使用原接口。自然语言检索、查询向量预算、混合召回与RAG将在下一阶段接入。

## 5. 为什么先使用精确检索

当前数据量较小，先用pgvector余弦距离精确排序，避免近似索引召回误差干扰初期评估。本次仅增加workspace_id B-tree索引，没有创建HNSW/IVFFlat。

后续要创建近似索引时，应先测量资料量、EXPLAIN、延迟与召回率。不同维度需要独立的类型转换/部分索引或独立配置分区；不能直接给混合维度字段建立一个固定维度的近似索引。

## 6. Docker连接与部署

| 后端位置 | PostgreSQL主机 | 端口 |
| --- | --- | --- |
| Windows本机 | 127.0.0.1 | 5432 |
| 同一Compose网络内API/worker | postgres | 5432 |

compose.yaml和CI数据库镜像已切换至相同固定版本。Python依赖pgvector已加入pyproject.toml和uv.lock。

后续重新部署命令（项目根目录）：

```powershell
docker compose --env-file .env --env-file backend/.env --env-file deploy/.env.runtime -f compose.yaml -f deploy/compose.v0.yaml up -d --build
```

迁移命令（backend目录）：

```powershell
.venv/Scripts/python.exe -m alembic upgrade head
```

## 7. 本机备份与验证记录（2026-11-04）

切换前停止API/worker，使用pg_dump -Fc备份praxis数据库；备份路径：backend/var/pgvector-upgrade-20261104/praxis-before.dump。已通过pg_restore --list校验可读取目录，另保存不含角色密码的globals.sql。该备份不是附件全备份；本次不修改附件内容。

开发库已迁移至d49f50c17404。独立praxis_test完整回归79项通过，包含pgvector落库、距离排序、不同模型/维度隔离、空间隔离及删除后不可检索。外部模型响应使用Mock，没有付费调用供应商。

## 8. 学习顺序

1. 理解embedding、vector字段与余弦距离的区别。
2. 阅读ChunkEmbedding模型和迁移，理解组合外键与来源追踪。
3. 阅读worker最终事务，理解外部调用与数据库原子提交的边界。
4. 阅读vector_search，理解模型一致性、权限过滤与CASE保护。
5. 用测试中的二维向量手算距离，再运行真实数据库测试。
6. 后续加入真实查询评估集，再实现查询向量生成、RRF混合检索和引用问答。

官方参考：
- https://github.com/pgvector/pgvector
- https://github.com/pgvector/pgvector-python

### 部署验收

- 已在本机切换镜像并重建启动API、worker和web。
- PostgreSQL与API容器健康；经8080前端代理访问/api/health/ready返回200，database=ok。
- 扩展实测版本0.8.7；开发库迁移版本d49f50c17404。
- Alembic check无待生成差异；Ruff检查与格式检查通过；Docker前端生产构建通过。
- 切换时开发库没有可回填向量，chunk_embeddings为0行；后续在知识库点击向量化后自动落入新表。检索链路已通过测试库中的模拟供应商向量验证。
