# 本地与Docker启停对照（前端8000，后端8090）

| 项目 | 本地开发 | Docker部署 |
| --- | --- | --- |
| 前端入口 | http://localhost:8000 | http://localhost:8000 |
| API文档 | http://127.0.0.1:8090/docs | http://127.0.0.1:8090/docs |
| API与worker | 本机Python进程 | 独立容器 |
| PostgreSQL | Docker容器，127.0.0.1:5432 | 相同数据库容器与数据卷 |
| 修改代码 | API自动重载；前端热更新；worker需手动重启 | 重新构建并创建容器 |
| 停止程序 | 各终端Ctrl+C | docker compose stop |

## 共用准备

在项目根目录PowerShell执行，后续Docker命令复用该参数数组：

```powershell
cd D:\a_code\praxis
$composeArgs = @(
  '--env-file', '.env',
  '--env-file', 'backend/.env',
  '--env-file', 'deploy/.env.runtime',
  '-f', 'compose.yaml',
  '-f', 'deploy/compose.v0.yaml'
)
```

## 本地启动

先在上述终端停止Docker应用、保留数据库：

```powershell
docker compose @composeArgs stop api worker web
docker compose @composeArgs up -d postgres
```

确认backend/.env内DB_HOST=127.0.0.1、DB_PORT=5432。另开三个PowerShell终端分别执行：

```powershell
# 终端1：API
cd D:\a_code\praxis\backend
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8090
```

```powershell
# 终端2：worker
cd D:\a_code\praxis\backend
uv run python -m app.worker
```

```powershell
# 终端3：前端
cd D:\a_code\praxis\web
$env:PORT = '8000'
pnpm dev
```

停止：上述三个终端分别按Ctrl+C。数据库可继续运行；需要停止时在项目根目录执行docker compose @composeArgs stop postgres。

## Docker启动

先在本地三个终端Ctrl+C，释放端口并停止本地worker。随后在已设置composeArgs的项目根目录终端执行：

```powershell
# 首次启动、代码更新或环境配置更新后
docker compose @composeArgs up -d --build

# 没有代码和配置变更时启动
docker compose @composeArgs up -d

# 查看状态与后台日志
docker compose @composeArgs ps
docker compose @composeArgs logs -f api worker

# 只停止应用，数据库继续运行
docker compose @composeArgs stop api worker web

# 停止全部，包括数据库
docker compose @composeArgs stop
```

日志界面按Ctrl+C只会停止跟踪日志，不会停止容器。stop保留容器和数据卷；不执行down -v。

## 端口配置位置

- 本地前端端口：启动时的PORT环境变量。
- 本地API端口：uvicorn命令的--port 8090。
- 本地前端代理：web/.umirc.ts中的target=http://127.0.0.1:8090。
- Docker端口映射：deploy/compose.v0.yaml，web为8000:8080，api为8090:8000。
- Docker内部：Nginx监听8080并代理api:8000，API监听8000；主机映射负责提供统一的8000/8090入口。

本地和Docker应用两种方式择一运行，数据库可一直复用。修改Compose文件后需要up -d才能应用；本次只调整文件，没有自动切换你当前的运行方式。
