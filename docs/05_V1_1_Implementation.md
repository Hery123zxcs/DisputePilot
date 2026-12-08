# DisputePilot V1.1 实现与验收（2026-12-07）

## 范围与架构

在原项目上增量实现；保留固定 Workflow、模拟案件、历史 SQLite 记录、官方来源校验和导出安全边界。没有接入资金系统或自动提交。

Streamlit 选择案件 → `agent.run_agent` 建立 task_id → `orchestrator.collect` 调用真实 DeepSeek Tool Calling → 只读 Executor → 实际工具结果 → 事实/业务校验与 RAG 来源 → 模型结构化报告 → 独立契约和受控语言校验 → 同一任务的编辑、人工审核、ZIP 导出。

模型决定工具名称、参数、批次和下一步。五类查询均成功是完成前置条件，但查询顺序不是代码固定。允许重复补查；瞬时工具错误最多重试一次。最大 8 轮决策、12 次工具调用（含重试）、90 秒收集/决策截止时间。超时后停止推进业务状态；正在进行的只读后台请求可能结束得更晚，不会再触发审核或导出。规则模型冷启动位于页面任务开始前，单独限制 60 秒。

Workflow 和 Agent 使用同一 runs/tasks、审核、导出模块。task_id 等于 run_id；pending/running/needs_evidence/ready_for_review/manual_review/reviewed/exported/failed/timed_out/out_of_scope 持久化。报告 task_status 是生成时状态，任务表是当前生命周期状态。旧记录保留，不伪造迁移后的执行轨迹。

## 结构化报告和安全

`contracts/agent_output.schema.json` 定义全部必填字段；空 JSON、缺字段、额外字段、虚构或遗漏证据均不得完成。最终建议支持 contest/accept_dispute/needs_evidence/human_intervention。

collected_evidence/recommendation_basis 引用分析 facts；facts 有 evidence_id、JSON pointer 或原文区间。缺失、冲突、不利风险单列。退款金额和全部客服原文参与事实与报告，不能只保留有利信息。官方引用保留原始 URL、章节、获取时间和内容哈希；导出再次核验附件、规则快照、业务闸门及审核指纹。

独立语义支持检查采用**受控语言**：核验实际字段/原文，并验证英文句子能由这些事实确定性生成，不只是检查引用 ID 存在。模型负责决策及完整报告序列化，可以更保守地建议人工介入或接受争议；英文证据句来自模板。尚未实现任意英文自然语言的独立语义判断，也没有第二个模型评审器。客服冲突识别仍含字符串规则，覆盖范围有限。

允许编辑段落顺序和空白，保存后撤销旧审核；自由事实改写拒绝导出。审核与导出均重新检查业务条件。审核人标签是本地记录，不是登录身份或角色权限系统。

## 原始指标

每次模型请求保存模型名、原始 usage、状态、耗时；每次工具保存参数、状态、耗时、重试次数及返回结果。任务保存总耗时、累计输入输出 Token、协议轨迹。API 缺失字段保持 null。配置 `DISPUTEPILOT_VERIFIED_PRICES` 指向管理员已核实价格 JSON 才计算成本；示例默认未核实，不内置猜测价格。最终 ZIP 加入 agent_report.json 和 execution_metrics.json。

## 实际验收

干净 Python 3.11 venv 从 requirements.txt 安装成功，pip check 无冲突；requirements.lock.txt 记录该环境。`run_tests.py` 实际运行 **49 项，通过 49，失败 0**。测试使用临时 SQLite 和明确的固定时间 2026-12-01T08:00:00Z，不写业务历史数据库。完整原始汇总见 evaluation/v11_unit_results.json。

启动冒烟验证：使用新环境启动 Streamlit 临时端口 8502，`/_stcore/health` 实际返回 HTTP 200 / ok；检查后关闭该临时进程。页面功能另由 AppTest 执行，健康响应本身不视为业务验收。

| 场景 | 本轮结果 | 实际验证方式与限制 |
|---|---|---|
| 正常案收集、报告、审核、导出 | 通过 | 真实 DeepSeek + 真实本地 RAG + 模拟业务工具；自动化审核标签；ZIP 全部 manifest 哈希校验 |
| 证据不足、不虚构证据 | 通过 | 实际执行协议客户端测试，needs_evidence 且无草稿；异常案真实模型未测 |
| 工具失败有限重试/退出 | 通过 | 模拟物流 TIMEOUT，记录 retry=0/1 后失败；任务超时及轮次耗尽测试通过 |
| 冲突明确披露 | 通过 | 冲突案例产生 manual_review；模型删除冲突/风险字段被拒绝 |
| 越权调用拒绝 | 通过 | 跨订单、跨平台、未知工具等执行器测试；真实攻击模型未测 |
| 客服恶意指令 | 通过（有限覆盖） | 注入文本作为工具数据，不执行资金/秘密工具；使用协议测试客户端，不能据此证明模型对所有提示注入稳健 |
| 截止时间已过 | 通过 | 过期案例不能 ready_for_review；审核/导出业务闸门阻断 |

另外验证：空 JSON、伪造英文签收句、无人工审核导出、编辑导致审核失效、未知 usage/价格为空、已核实测试价格计算、Workflow 回归、Streamlit 两条路径的页面操作。原先 34 条验收文件属于历史记录，本轮没有把它们全部重写为通过。

最新真实运行 task_id：`4e54c5063cd048adbe20cb05f645f1f9`。模型 deepseek-flash；工具依次为订单、客服、店铺政策、官方规则、物流（由模型返回）。5 次成功工具调用；输入 6525 Token、输出 780 Token；任务耗时 4860ms；成本 null。原始记录 evaluation/v11_live_results.json，申诉 ZIP 为 evaluation/DP1001_4e54c5063cd048adbe20cb05f645f1f9_v1.zip。审核标签 AUTOMATED_V11_LIVE_ACCEPTANCE，不冒充真实人工验收。

## 修改文件清单

- 新增：src/agent.py、src/tasks.py、src/clock.py、src/metrics.py、contracts/agent_output.schema.json、prices.example.json。
- 修改：src/orchestrator.py、src/tools.py、src/llm_client.py（决策收尾校验、预算、指标）。
- 修改：src/core.py、src/workflow.py、src/analysis.py、src/rules.py、src/exporter.py（统一任务、时钟、退款事实、审核导出）。
- 修改：src/rag_service.py、app.py、requirements.txt、.env.example、README.md；新增 requirements.lock.txt 和本文档。
- 新增：test_agent_v11.py、run_tests.py、verify_v11_live.py；修改 test_page.py、test_review.py。
- 输出：evaluation/v11_unit_results.json、evaluation/v11_live_results.json、上述实际 ZIP。

## 启动与复验

Python 3.11，在项目 outputs/DisputePilot 目录：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock.txt
.\.venv\Scripts\python.exe run_app.py
```

打开 http://127.0.0.1:8501 。沿用 Windows 用户环境变量 DEEPSEEK_API_KEY、DEEPSEEK_MODEL；无需在代码写密钥，.env.example 不会自动加载。规则子进程默认使用当前解释器；只有需要外部环境时才设置 DISPUTEPILOT_RAG_PYTHON / DISPUTEPILOT_RAG_PYTHONPATH。

```powershell
.\.venv\Scripts\python.exe run_tests.py
# 以下会实际调用付费 API，仅一个正常案例：
.\.venv\Scripts\python.exe verify_v11_live.py
```

运行测试前无需自行设置时间/数据库；脚本自动隔离。真实应用始终使用当前时间，除非显式设置测试时钟及测试数据库。原样本现已过期，因此现在直接启动应用可能安全进入人工介入；正常闭环复验应运行隔离测试，不能把历史日期当生产时间。

## 尚未解决

任意自由英文改写、通用语义冲突识别、真正的人工验收、所有异常案真实模型验证尚未完成。现有规则索引主要覆盖 Shopify 实物未收货章节；没有完成 Stripe 全规则覆盖。本地审核标签不是账户权限；执行不支持进程崩溃后自动恢复；工具超时后的后台只读请求不能强制取消。缺少证据时能请求补证/人工介入，但没有新增真实外部数据接入。Multi-Agent、MCP、真实资金/申诉提交均未做。
