# 面试 Agent 系统与交互实现

[返回项目首页](../README.md)

## 分层

| 层次 | 职责 | 入口 |
| --- | --- | --- |
| Vue 前端 | 准备、面试、复盘和后台界面 | [views](../frontend/src/views/)、[路由](../frontend/src/router/index.js) |
| HTTP 与会话 | 鉴权、会话操作、逐轮数据与分段响应 | [sessions.py](../backend/app/api/sessions.py)、[前端接口](../frontend/src/api/sessions.js) |
| 编排 | 计划、候选动作、检索工具、题目解析 | [planning.py](../backend/app/agent/planning.py)、[graph.py](../backend/app/agent/graph.py) |
| 评分与报告 | 回答评分、证据约束与汇总 | [scoring.py](../backend/app/agent/scoring.py)、[report.py](../backend/app/agent/report.py) |
| 存储与检索 | MySQL 业务数据及可重建题库向量索引 | [models.py](../backend/app/db/models.py)、[question_bank.py](../backend/app/services/question_bank.py)、[vector_store.py](../backend/app/services/vector_store.py) |

## 一道题如何生成

图先读取已作答轮次、短期和长期记忆、历史维度分数，再依据计划生成当前允许的动作。维度覆盖、追问深度和最大轮次会约束动作集合。检索分支可调用题库工具；追问分支使用上一轮上下文。

模型返回结果需解析为题目结构，处理字段偏差并经过校验后交给接口层。澄清是独立交互，不计为新的作答轮次。实现分别见 [graph.py](../backend/app/agent/graph.py)和[clarification.py](../backend/app/agent/clarification.py)。

## 分段响应与前端状态

[streamQuestion](../frontend/src/api/sessions.js)读取响应流，以换行分隔事件，处理 `start`、`delta` 和 `done`。`TextDecoder` 处理跨分块文本，未完成的行保留到下一次读取；传输中断时提示重试并释放 reader。

这是已确认题干的分段传输，不等同于把模型生成过程中的原始 token 直接展示给用户。页面可以通过传入的取消信号停止请求。

## 会话操作的一致性边界

[serialize_session_operation](../backend/app/services/session_execution.py)使用进程内的会话操作锁，并在等待锁前结束鉴权打开的读事务，避免等待者长期持有连接或复用旧快照。

进程内锁只约束同一进程中的同类会话操作，不能直接提供多 worker 或多实例之间的互斥。项目启动说明因此要求先使用单 API worker；跨进程场景仍需结合接口中的事务与数据库锁设计验证。

[回归测试](../backend/tests/test_interview_guardrails.py)包含面试规则、接口和并发场景；未配置 `INTERVIEW_TEST_MYSQL_URL` 时，不能把基础 SQLite 测试结果当作 MySQL 行锁验证结果。

## 演示路径

使用合成简历和岗位描述创建面试 → 查看准备分析 → 获取题目 → 请求澄清 → 提交回答 → 观察追问或换题 → 结束并查看报告。再通过后台演示题库维护与会话查看，展示界面状态和接口数据的对应关系。
