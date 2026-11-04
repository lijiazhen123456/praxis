# praxis

#### 介绍
个人成长系统练习

#### 软件架构
软件架构说明


#### 安装教程

依赖：Docker Desktop、Python 3.12 + uv、Node.js 18+ + pnpm。

1. 准备本地配置（`*.env` 已被 Git 忽略，需要自己生成）

   ```bash
   cp .env.example .env                          # 数据库管理员密码 POSTGRES_ADMIN_PASSWORD
   cp backend/.env.example backend/.env          # 后端连接信息与应用角色密码 DB_PASSWORD
   ```

2. 启动数据库

   ```bash
   docker compose up -d
   docker compose ps        # 等待 praxis-postgres-1 状态为 healthy
   ```

   首次启动（数据卷为空）时会执行 `deploy/postgres/initdb/01-create-app-role.sh`，用
   `backend/.env` 里的 `DB_PASSWORD` 创建只具备登录权限的应用角色 `praxis_app`，
   并预留建表后的默认 DML 授权。该脚本只在空数据卷上运行一次。

3. 初始化表结构（Alembic，必须用迁移账号，不能用应用角色）

   ```bash
   cd backend
   uv run alembic current          # 空库应输出空，之后再升级
   uv run alembic upgrade head
   ```

   迁移脚本位于 `backend/migrations/versions/`。业务表建在 `app` schema，迁移账号拥有表，
   `praxis_app` 只通过默认权限获得 DML。修改模型后先 `alembic revision --autogenerate -m "..."`，
   人工审查生成的脚本，再 `upgrade head`。

4. 启动后端

   ```bash
   cd backend
   uv sync
   uv run uvicorn app.main:app --reload --port 8000
   ```

5. 启动前端（umi 默认也占用 8000，需显式换端口）

   ```bash
   cd web
   pnpm install
   PORT=8001 pnpm dev        # Windows PowerShell: $env:PORT=8001; pnpm dev
   ```

   开发代理把 `/api/*` 转发到 `http://127.0.0.1:8000`，见 `web/.umirc.ts`。

#### 使用说明

1. 探活：`GET http://127.0.0.1:8000/health/live` → `{"status":"ok",...}`，不依赖数据库。
2. 就绪：`GET http://127.0.0.1:8000/health/ready` → `{"status":"ok","database":"ok"}`，会真实执行
   `SELECT 1`；数据库不可用时返回 503 `{"detail":"数据库暂不可用"}`，具体原因写在服务日志里。
3. 接口文档：`http://127.0.0.1:8000/docs`。
4. 前端页面 `http://127.0.0.1:8001/` 提供“检查后端连接”按钮，验证前后端代理链路。

#### 常见问题

- `/health/ready` 返回 503：先看后端日志中的 `数据库就绪检查失败: ...` 原文。常见原因是
  `backend/.env` 的 `DB_PASSWORD` 与数据库里 `praxis_app` 的密码不一致，可用
  `docker compose exec postgres psql -U praxis_admin -d praxis` 手工核对 / 修正：
  `ALTER ROLE praxis_app WITH PASSWORD '<新密码>';`
- 改了 `backend/.env` 的密码后容器里没有生效：初始化脚本只在空数据卷执行，已存在的卷需要手工
  `ALTER ROLE`，或者 `docker compose down -v` 重建（会清空本地数据）。
- 迁移报 `schema "app" does not exist`：老数据卷没跑过初始化脚本，手工补一次
  `CREATE SCHEMA IF NOT EXISTS app AUTHORIZATION praxis_admin;`（脚本里已有的分支见
  `deploy/postgres/initdb/01-create-app-role.sh`）。

#### 参与贡献

1.  Fork 本仓库
2.  新建 Feat_xxx 分支
3.  提交代码
4.  新建 Pull Request


#### 特技

1.  使用 Readme\_XXX.md 来支持不同的语言，例如 Readme\_en.md, Readme\_zh.md
2.  Gitee 官方博客 [blog.gitee.com](https://blog.gitee.com)
3.  你可以 [https://gitee.com/explore](https://gitee.com/explore) 这个地址来了解 Gitee 上的优秀开源项目
4.  [GVP](https://gitee.com/gvp) 全称是 Gitee 最有价值开源项目，是综合评定出的优秀开源项目
5.  Gitee 官方提供的使用手册 [https://gitee.com/help](https://gitee.com/help)
6.  Gitee 封面人物是一档用来展示 Gitee 会员风采的栏目 [https://gitee.com/gitee-stars/](https://gitee.com/gitee-stars/)

## V0 当前入口与学习资料

V0不涉及AI。容器部署后访问 http://127.0.0.1:8080 ，使用已有本机访问凭据。

- [V0运行与验收手册](docs/V0运行与验收手册.md)
- [D01–D40逐日学习笔记](docs/V0逐日学习笔记.md)
- [开发每日计划](docs/系统开发与学习每日计划.md)
- [本人七天自用记录](docs/V0自用验收记录.md)

## Embedding 第一阶段

知识库现已提供资料向量化后台作业、外发确认和状态查看。
配置、运行、边界与学习说明见 [Embedding第一阶段逻辑与学习说明](docs/Embedding第一阶段逻辑与学习说明.md)。
现已接入pgvector，继续复用PostgreSQL 17；混合检索后续接入。详见 [pgvector接入逻辑与学习说明](docs/pgvector接入逻辑与学习说明.md)。
