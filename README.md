# 面试 Agent · Interview Agent

面向桌面浏览器的中文技术面试练习应用：输入岗位描述和简历要点，进行带追问与澄清的一问一答，结束后查看逐题评分和复盘建议。

**Vue 3 / Pinia · FastAPI · LangGraph · MySQL · Qdrant**

## 界面预览

以下为真实前端运行截图，题目、回答与评分均为合成演示数据。运行环境见[截图说明](docs/screenshots/README.md)。

![模拟面试（演示数据）](docs/screenshots/02-interview.png)

[岗位准备](docs/screenshots/01-start.png) · [复盘报告](docs/screenshots/03-report.png)

## 完整流程

```mermaid
flowchart LR
    A[岗位与简历准备] --> B[计划与选题]
    B --> C[作答或澄清]
    C --> D[评分与证据]
    D --> E{继续面试}
    E -->|追问或换题| B
    E -->|结束| F[复盘报告]
```

| 模块 | 能力 |
| --- | --- |
| 面试准备 | 岗位描述、简历上传或手动填写、岗位匹配分析 |
| 模拟面试 | 题干分段展示、跨轮追问、题意澄清、轮次与结束规则 |
| 评分复盘 | 能力维度评分、回答证据、逐题记录与建议 |
| 管理后台 | 题库维护、会话查看、用户及反馈管理 |

## 关键实现

- **计划与出题编排**：[LangGraph](backend/app/agent/graph.py)结合覆盖维度、历史回答和候选动作决定检索、换题、追问或结束。
- **题库索引**：MySQL 保存题库原始数据，Qdrant 作为可重建的向量索引；见[题库服务](backend/app/services/question_bank.py)。
- **题干分段展示**：[前端流读取](frontend/src/api/sessions.js)解析服务端事件，支持取消与传输失败处理；展示的是已确认题干的分段传输。
- **会话一致性**：[接口层](backend/app/api/sessions.py)与[操作串行化](backend/app/services/session_execution.py)处理会话操作；进程内锁的边界和单 worker 启动要求见[实现说明](docs/architecture.md)。
- **回归测试**：[面试规则与接口](backend/tests/test_interview_guardrails.py)、[题库测试](backend/tests/test_question_bank.py)。

## 本地运行

准备 Python 3.12、Node.js 24、MySQL 和本地 Qdrant。复制 `backend/.env.example` 为 `backend/.env`，配置数据库、独立 JWT 密钥及模型服务；完整步骤见[开发与运行说明](docs/development.md)。

在 `backend/` 安装依赖并完成配置后：

```sh
python -m pip install -r requirements.txt
python -m scripts.init_db
python -m scripts.import_questions --migrate
python -m uvicorn app.main:app --host 127.0.0.1 --port 8001
```

首次启动使用一个 API worker。另开终端，在 `frontend/` 执行：

```sh
npm ci
npm run dev
```

浏览器访问 `http://localhost:5173`。管理员角色需由数据库维护者授予，仓库不提供预置管理员凭证。

## 验证

```sh
# frontend/
npm run build

# backend/
python -m unittest discover -s tests
```

基础后端测试使用 SQLite 和模拟服务；MySQL 行锁场景需独立测试实例，配置方法见[后端说明](backend/README.md)。

## 文档与数据

- [系统与交互实现](docs/architecture.md)：数据流、分段传输、会话操作和源码入口。
- [开发与运行说明](docs/development.md)：环境准备、初始化和密钥配置。
- [后端说明](backend/README.md)：迁移与索引维护。

真实简历、作答、反馈、数据库备份和 `.env` 不入库。配置外部模型、嵌入或文档解析服务后，相应功能会发送所需数据；演示使用合成资料。
