"""数据库中文数据字典；在模型导入完成后应用到SQLAlchemy元数据。"""

TABLE_COMMENTS = {
    "users": "用户：保存身份邮箱与显示名称",
    "user_profiles": "用户学习档案：时区、学习背景、方向与每周时间预算",
    "workspaces": "工作空间：业务数据隔离边界与个人空间归属",
    "memberships": "空间成员：用户在空间中的角色",
    "goals": "成长目标：目标描述、状态与期望完成日期",
    "projects": "实践项目：业务问题、价值假设和验收要求",
    "tasks": "正式任务：归属目标或项目、执行状态、估时与验收标准",
    "task_dependencies": "任务依赖：记录任务执行前必须完成的前置任务",
    "task_transitions": "任务状态变更历史：操作者、前后状态、版本与原因",
    "weekly_plans": "周计划：时间容量、任务安排草稿与确认状态",
    "plan_revisions": "周计划修订：保存计划变更的历史快照",
    "plan_items": "周计划明细：任务顺序与本周分配时间",
    "study_sessions": "学习会话：任务投入起止时间、分钟数与笔记",
    "artifact_versions": "产物版本：保存证据来源、文件摘要与版本信息",
    "evidence": "任务证据：关联任务与具体产物版本，记录运行或验证结果",
    "task_acceptances": "任务验收记录：操作者、验收理由与不可变输入快照",
    "custom_skills": "空间自定义技能：技能编码、名称与归档标记",
    "goal_skills": "目标技能要求：目标等级与自评等级",
    "ratings": "技能评级历史：基于证据和量表的评级及理由",
    "reviews": "周复盘：周次、修订、快照、总结与后续行动",
    "evaluations": "评估记录：固定用例集、数据集版本与评估报告",
    "documents": "知识资料：原文文件、内容哈希、有效索引版本和删除状态",
    "chunks": "知识片段：按资料版本切分的正文与原文定位",
    "jobs": "知识后台作业：资料导入与删除的队列、租约和重试状态",
    "ai_draft_confirmations": "AI草稿确认：幂等请求摘要与已创建任务结果",
    "ai_runs": "AI生成运行与调用账本：输入、Prompt、草稿、预算、用量与确认结果",
    "embedding_runs": "向量化作业：资料版本、模型配置、调用状态、用量与历史向量结果",
    "chunk_embeddings": "片段向量索引：pgvector向量及其空间、资料、片段和生成作业来源",
}

COMMON_COMMENTS = {
    "id": "记录唯一标识（UUID）",
    "created_at": "记录创建时间（带时区）",
    "updated_at": "记录最近更新时间（带时区）",
    "version": "记录版本号，用于乐观并发控制",
    "workspace_id": "所属工作空间标识，用于数据隔离",
    "user_id": "关联用户标识",
    "actor_id": "执行操作的用户标识",
    "goal_id": "关联成长目标标识",
    "project_id": "关联实践项目标识",
    "task_id": "关联任务标识",
    "document_id": "关联知识资料标识",
    "chunk_id": "关联知识片段标识",
    "run_id": "生成该向量的Embedding作业标识",
    "plan_id": "关联周计划标识",
    "artifact_version_id": "关联的具体产物版本标识",
    "evidence_id": "关联证据标识",
    "title": "标题",
    "name": "名称",
    "description": "详细描述",
    "deleted_at": "软删除时间；为空表示未删除",
    "timezone": "IANA时区名称，例如Asia/Shanghai",
    "week_start": "所属周的起始日期",
    "revision": "业务内容修订序号",
    "snapshot": "操作或业务内容的历史快照（JSON）",
    "summary": "摘要或总结",
    "reason": "操作或判断的理由",
    "position": "排列顺序",
    "minutes": "时间投入或分配量，单位：分钟",
    "started_at": "开始时间（带时区）",
    "finished_at": "结束时间（带时区）",
    "object_key": "文件在对象存储中的键；当前实现为本地相对路径",
    "sha256": "文件内容SHA256摘要，用于完整性校验与去重",
    "request_id": "客户端请求唯一标识，用于幂等控制",
    "payload_hash": "规范化请求内容的SHA256摘要，用于检测幂等请求冲突",
    "lease_token": "执行租约令牌，用于阻止过期worker覆盖结果",
    "usage": "供应商返回的Token等用量（JSON）；为空表示未知",
    "draft": "可编辑的业务草稿（JSON）",
    "skill_code": "关联技能编码",
}

COLUMN_COMMENTS = {
    "users": {"email": "规范化后的用户邮箱，去除首尾空白并转小写", "display_name": "用户显示名称"},
    "user_profiles": {
        "background": "用户学习或工作背景",
        "direction": "主要成长方向",
        "weekly_minutes": "每周可投入学习时间，单位：分钟",
        "initialized": "是否已完成个人档案初始化",
    },
    "workspaces": {"personal_owner_id": "个人空间所属用户标识；非个人空间可为空"},
    "memberships": {"role": "空间角色：owner所有者、member成员"},
    "goals": {
        "status": "目标状态：active进行中、paused暂停、completed完成、archived归档",
        "target_date": "目标期望完成日期",
    },
    "projects": {
        "template_key": "项目模板标识，用于空间内模板实例去重",
        "business_problem": "项目要解决的业务问题",
        "value_hypothesis": "预期产生的价值及其验证假设",
        "acceptance": "项目验收要求",
    },
    "tasks": {
        "status": (
            "任务状态：todo待办、doing执行中、blocked阻塞、"
            "pending_acceptance待验收、done完成、archived归档"
        ),
        "priority": "任务优先级数值，范围1至5",
        "due_date": "任务截止日期",
        "estimate_minutes": "任务初始预计耗时，单位：分钟",
        "remaining_minutes": "任务剩余预计耗时，单位：分钟",
        "acceptance": "任务验收标准列表（JSON数组）",
    },
    "task_dependencies": {"depends_on_id": "必须先完成的前置任务标识"},
    "task_transitions": {
        "from_status": "变更前任务状态",
        "to_status": "变更后任务状态",
        "task_version": "本次状态变更关联的任务版本号",
    },
    "weekly_plans": {
        "budget_minutes": "周总时间预算，单位：分钟",
        "capacity_minutes": "扣除缓冲后的可承诺时间容量，单位：分钟",
        "status": "计划状态：draft草稿、confirmed已确认",
        "draft": "规则引擎生成的计划草稿（JSON）",
    },
    "plan_items": {"minutes": "本周为该任务分配的时间，单位：分钟"},
    "study_sessions": {
        "ended_at": "会话结束时间；为空表示仍在进行",
        "minutes": "会话记录的实际投入分钟数",
        "note": "本次学习会话笔记",
    },
    "artifact_versions": {
        "artifact_id": "逻辑产物标识；多个修订版本共享此标识",
        "uri": "产物的外部来源链接",
        "sensitivity": "产物敏感级别，默认private",
    },
    "evidence": {"run_result": "产物运行或验证结果说明"},
    "task_acceptances": {"command_key": "验收命令幂等标识，防止重复验收"},
    "custom_skills": {"code": "空间内唯一技能编码", "archived": "是否已归档"},
    "goal_skills": {
        "target_level": "目标要求的技能等级，范围1至3",
        "self_level": "用户自评技能等级，范围0至3；可为空",
    },
    "ratings": {"level": "本次技能评级等级", "rubric_version": "本次评级采用的量表版本"},
    "reviews": {
        "status": "复盘业务状态",
        "next_actions": "复盘提出的后续行动（JSON）",
        "request_id": "生成复盘草稿的幂等请求标识",
    },
    "evaluations": {
        "dataset_version": "评估数据集版本标识",
        "cases": "评估用例内容（JSON）",
        "report": "评估结果报告（JSON）",
    },
    "documents": {
        "status": "资料处理状态：queued、ready、failed、deleting或deleted",
        "active_version": "当前生效的片段索引版本；为空表示没有有效索引",
    },
    "chunks": {
        "index_version": "该片段所属的资料索引版本",
        "position": "片段在该资料索引版本中的顺序",
        "content": "片段正文",
        "locator": "原文定位信息（JSON），包含行号、偏移与长度",
    },
    "jobs": {
        "kind": "知识作业类型：ingest导入、delete删除",
        "status": "作业状态：queued排队、processing处理、succeeded成功、failed失败",
        "attempts": "已领取执行的尝试次数",
        "lease_until": "执行租约到期时间",
        "error": "处理失败原因摘要",
    },
    "ai_draft_confirmations": {"result": "确认创建的任务标识等结果（JSON）"},
    "ai_runs": {
        "input": "生成请求的输入快照（JSON）",
        "model": "本次调用的模型名称",
        "provider_url": "模型供应商基础地址，不含密钥",
        "prompt_version": "Prompt模板版本",
        "prompt_hash": "Prompt完整文本的SHA256摘要",
        "prompt_text": "本次调用的Prompt文本快照",
        "status": "运行状态：queued、running、ready、confirmed、failed、unknown或cancelled",
        "budget_day": "预算归属日期，按UTC日统计",
        "reserved_tokens": "入队时保守预留的Token数量",
        "charged_tokens": "预算账本记账的Token数量",
        "max_output_tokens": "本次调用请求的输出Token上限",
        "pricing": "本次调用使用的单价与币种快照（JSON）",
        "estimated_cost": "按用量和配置单价计算的估算费用文本",
        "elapsed_ms": "模型调用耗时，单位：毫秒",
        "error_code": "分类错误码",
        "error_message": "可展示的错误摘要",
        "result": "经校验的原始模型生成结果（JSON）",
        "draft": "用户编辑并保存的任务草稿（JSON）",
        "confirmation": "正式任务创建确认结果（JSON）",
    },
    "embedding_runs": {
        "document_version": "本次向量化使用的资料索引版本",
        "config": "供应商地址、模型、维度及revision配置快照，不含密钥",
        "status": "向量化状态：queued、running、ready、failed、unknown或deleted",
        "vectors": "历史兼容向量结果（JSON），检索使用chunk_embeddings",
        "error": "失败或结果未知的原因摘要",
    },
    "chunk_embeddings": {"embedding": "pgvector原生向量；仅在相同模型配置和维度内比较距离"},
}


def apply_comments(metadata):
    for table in metadata.tables.values():
        if table.name in TABLE_COMMENTS:
            table.comment = TABLE_COMMENTS[table.name]
        for column in table.columns:
            comment = COLUMN_COMMENTS.get(table.name, {}).get(column.name)
            if comment is None:
                comment = COMMON_COMMENTS.get(column.name)
            if comment is not None:
                column.comment = comment
