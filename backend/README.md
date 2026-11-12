# 面试 Agent 后端

## 题库迁移

在后端目录运行。升级已有实例时，先停掉旧版 API 和题库导入脚本，让旧管理端文件保持稳定。

```powershell
python -m scripts.import_questions --migrate
uvicorn app.main:app --port 8001
```

迁移读取 `data` 下的题库 JSON，包括旧管理端题目。它保留原题号，可以重复执行。若曾通过 `--file` 导入目录之外的种子题，请用原文件再次执行 `python -m scripts.import_questions --file <路径>`。MySQL 是当前题库的事实来源。备份题库时应备份 MySQL。

管理端新增和导入成功表示题目已经保存。列表 API 通过 `index_status` 返回 `pending` 或 `indexed`。后台线程按批同步 Qdrant，失败后等待一分钟再重试。待同步题目已可用于普通列表和按维度兜底，删除的题目会立即从业务查询中移除。

向量库恢复后会自动追上待同步变更。若整个集合需要重建，先准备好目标集合，再运行 `python -m scripts.import_questions --reindex`。本地 Qdrant 使用单 API worker。多进程部署使用 Qdrant 服务端模式。

## 模型调用与延迟

同一 API 进程内，同一场面试的重复出题、评分和报告请求会依次进入各自的操作。等前一个请求完成后，后续请求读取已提交的结果。跨进程由 MySQL 行锁和唯一约束保证写入一致性。

启用 Uvicorn 的 INFO 日志后，从保存的日志按阶段计算请求数、P95 延迟和超时率。

```powershell
Get-Content .\uvicorn.log | python -m scripts.summarize_interview_metrics
```

`llm.chat` 的 count 是聊天模型调用次数。SDK 内部重试合并在一次调用的耗时中。API 阶段计时包含重复请求的等待时间。`document.extract` 和 `llm.chat` 单独记录底层超时，便于识别被 API 映射为其他状态码的失败。
