# AI第二任务：确认草稿并创建任务

流程：生成草稿 → 编辑与勾选 → 选择进行中的目标 → 确认创建 → 查看任务。
生成阶段不写正式任务；确认阶段不再调用模型。

## 代码入口
- backend/app/schemas/ai.py：确认请求和响应，复用任务验收标准校验。
- backend/app/models/ai.py：保存请求标识、内容哈希和创建结果。
- backend/app/services/ai_drafts.py：空间锁、幂等检查、目标权限与状态检查、批量创建。
- backend/app/routers/ai.py：POST /v1/workspaces/{workspace_id}/ai/task-drafts/confirm。
- backend/migrations/versions/a16c2d9e4101_add_ai_draft_confirmations.py：创建确认记录表。
- web/src/pages/ai-breakdown.tsx：加载目标、编辑、勾选、保存及结果反馈。
- backend/tests/test_ai_drafts.py：重复确认、内容冲突、非法批次、跨空间、事务回滚。

## 学习重点
1. Schema校验请求，ORM模型声明存储结构，两者不同。
2. 前端禁用按钮改善体验，后端幂等负责真正防重复。
3. 唯一键为 workspace_id + request_id；空间行锁将并发确认串行化。
4. 请求内容规范化后计算SHA256，相同标识但内容改变返回409。
5. TaskService复用现有正式任务规则，任务和确认记录同事务提交。
6. 确认结果保存创建时的任务ID，重试返回原结果而不是重新生成任务。

## 操作
在backend目录执行 `uv run alembic upgrade head`，重启后端。
前端访问 /ai-breakdown，生成后编辑并确认；保存后跳转 /tasks。

## 当前边界
草稿和前端请求标识仅在当前页面内存中；刷新后不恢复。网络错误后应在原页面重试。
若页面丢失且无法确定是否保存成功，应先检查任务列表，避免以新标识再次创建。
目标为必选，当前仅向active目标添加任务，不指定项目。
