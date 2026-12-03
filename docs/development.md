# 开发与运行说明

本文保留项目原有的配置、启动及开发说明。源码入口和当前功能概览见[项目首页](../README.md)。


面试 Agent 是一个面向桌面浏览器的中文技术面试练习项目。候选人可以根据岗位描述和简历进行一问一答的模拟面试，完成后查看逐题评分与复盘。

- **准备** · 填写岗位描述，上传简历或手动补充要点，查看岗位匹配分析。
- **面试** · AI 技术面试官分段显示题干，根据上一轮回答追问。候选人可以请求澄清题意，澄清不占作答轮次。
- **复盘** · 查看专业能力、表达逻辑和项目经验的评分、证据与练习建议。
- **管理** · 管理员可以维护题库、查看会话和处理候选人反馈。

## 项目结构

| 路径 | 用途 |
| --- | --- |
| `frontend/` | Vue、Pinia 和 Vite 构建的候选人端与管理端 |
| `backend/app/api/` | FastAPI 接口、身份鉴权与会话状态 |
| `backend/app/agent/` | LangGraph 出题编排、澄清、评分与报告 |
| `backend/app/services/` | 模型、文档解析、嵌入和题库索引 |
| `backend/tests/` | 面试规则、流式接口和题库回归测试 |

MySQL 保存账号、会话、反馈和题库原始数据。Qdrant 是可重建的题库向量索引，由后台任务同步。流式接口逐段发送已经确认的题干。

## 本地运行

准备 Python 3.12、Node.js 24 和一个 MySQL 实例。先创建空数据库 `interview_agent`，并给本地开发账号授予该库所需的权限。

### 后端

在项目根目录运行以下 PowerShell 命令。

```powershell
Set-Location backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

编辑 `backend/.env`，填写数据库配置，并取消 `JWT_SECRET` 的注释后填入独立的随机密钥。可以在本机用以下命令生成，生成值只保存到本地配置或部署密钥存储。

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

体验完整出题流程时，填写 `LLM__PROVIDER=openai` 以及所选 OpenAI 兼容服务的 `LLM__BASE_URL`、`LLM__MODEL` 和 `LLM__API_KEY`。Mock 配置可用于部分逻辑测试。配置模板默认使用本地 Qdrant 和本地简历解析。首次启动只运行一个 API worker。

```powershell
.\.venv\Scripts\python.exe -m scripts.init_db
.\.venv\Scripts\python.exe -m scripts.import_questions --migrate
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

首次迁移会载入少量示例题。已有数据库的迁移和重建索引方式见[后端说明](../backend/README.md)。

### 前端

另开终端，从项目根目录运行。

```powershell
Set-Location frontend
npm ci
npm run dev
```

在浏览器访问 `http://localhost:5173` 并注册候选人账号。Vite 会把 `/api` 转发到本机 `8001` 端口。管理员应由数据库维护者在确认账号归属后授予角色。项目未预置管理员账号或密码。

## 验证

在 `frontend/` 运行 `npm run build`。在 `backend/` 运行 `python -m unittest discover -s tests`。基础后端测试使用 SQLite 和模拟服务。若需要运行 MySQL 行锁测试，配置 `INTERVIEW_TEST_MYSQL_URL` 指向专用测试实例，测试会创建和清理临时数据库。

## 数据与密钥

- 只提交源码、配置模板和合成示例数据。将真实简历、作答、反馈、数据库备份、题库私有数据、日志及 `.env` 留在受控环境。
- 真实数据库和备份都可能含个人信息。限制访问、设置保留期限，并在分享日志或截图前清理个人信息与密钥。
- 配置云端模型、向量嵌入或 MinerU 后，项目会向对应服务发送该功能所需的数据。处理真实简历和作答前，先确认数据使用权限和供应商的数据处理要求。
- 对外部署时使用 HTTPS、独立密钥和最小权限数据库账号，并关闭调试模式。上面的命令用于本地开发。
