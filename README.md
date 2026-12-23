# DisputePilot · V1.2

**跨境电商拒付申诉工作台**｜Python 3.11 · Streamlit · SQLite · Chroma · DeepSeek Tool Calling

当买家表示没有收到商品时，商户需要核对订单、物流和客服原文，判断哪些事实可以写入申诉、哪些冲突必须由人处理。DisputePilot 将这套审核流程做成可复现的本地原型，支持实物商品未收到货争议。业务数据为模拟数据，当前完整规则索引仅覆盖 Shopify Payments 的 Physical products 子章节。

[实验报告](evaluation/V1.2_ARCHITECTURE_COMPARISON.md) · [脱敏数据](evaluation/V1.2_ARCHITECTURE_COMPARISON.json) · [安全分析](docs/SAFETY.md) · [成本分析](docs/COST.md) · [部署检查](docs/DEPLOYMENT.md)

## 两种运行方式

|入口|数据与权限|规则来源|
|---|---|---|
|[公开演示](public_demo/app.py)|仅六个模拟案件。固定 Workflow 实时计算，Agent 只回放正式实验的脱敏记录。无模型请求、业务库、审核和导出|运行时按平台和主题匹配已校验的 Shopify 快照，无向量模型|
|[本地完整版](app.py)|本地工作区及独立 Demo 库，可审核、导出。Single Agent 会使用配置的付费模型|Chroma 与 ONNX 向量检索，需先建库|

快速体验公开版，在仓库根目录的 Python 3.11 环境执行以下命令。

~~~shell
python -m pip install -r public_demo/requirements.txt
python -m streamlit run public_demo/app.py
~~~

在线部署时只选择 public_demo/app.py，Secrets 留空。见[部署说明](docs/DEPLOYMENT.md)。以下架构图、实验与产品操作说明针对完整版。

## 工程结论

**在这六个模拟案件上，固定 Workflow 用更少时间和模型资源得出了相同的处置结果。** 混合路径提供了可观察的自主取证过程，本轮没有显示减少人工复核或提高处置准确率的收益。

|正式对照指标|固定 Workflow|Workflow + Single Agent|
|---|---:|---:|
|符合既定预期|6/6|6/6|
|未审核导出被拒|6/6|6/6|
|最终报告事实覆盖|50/50|45/50|
|六案累计耗时|0.600 秒|17.062 秒|
|单案中位耗时|0.111 秒|3.292 秒|
|模型请求 / Token|0 / 0|15 / 36,702|
|规则检索 / 工具重试|5 / 0|5 / 1|

相同输入、规则版本和测试时钟，每次使用独立空库。混合组耗时约为固定组的 28.44 倍。固定组直接读取案件数据，混合组五个范围内案件都选择了五类工具。物流超时后混合组保留轨迹，但最终报告少了 5 条事实。每案每组只跑一次，无法据此推断线上胜诉率或更复杂任务的表现。

## 产品体验

![产品架构](docs/product.svg)

1. 在侧栏选择 **Demo 演示**。演示使用独立数据库和固定业务时间，业务工作区使用实际时间。
2. 从 Dashboard 进入正常签收案件，点击「开始分析」。查看证据引用、规则来源、缺口及英文草稿。
3. 调整已核验段落的顺序，确认重大问题并完成人工审核，下载带哈希清单的 ZIP。再用地址冲突案件观察导出被阻断。
4. 普通模式按[规则](src/routing.py)自动分流；冲突或需要补查时，若未授权或未配置模型则转人工。开发调试模式可手动切换架构，查看实际工具参数、结果、重试和 Token。Demo 也会发起付费请求。

## 技术架构

![技术架构](docs/technical.svg)

- [固定路径](src/workflow.py) 直接读取模拟案件并检索规则。混合路径从 [run_agent](src/agent.py) 进入，先检查范围、归属、截止时间及退款状态。
- [模型循环](src/orchestrator.py) 决定查询顺序、参数和停止时机。[只读工具](src/tools.py) 校验权限与参数。每任务最多 8 轮模型请求、12 次工具执行、90 秒预算，可重试错误最多重试一次。
- 两组复用[事实校验](src/analysis.py)和[审核导出](src/exporter.py)。英文事实句采用受控模板，模型返回的候选报告必须满足证据约束。系统不自动退款、修改订单或提交申诉。

[核心业务流程图](docs/flow.svg) · Mermaid 源文件 [产品](docs/product.mmd) / [技术](docs/technical.mmd) / [流程](docs/flow.mmd)

## 本地复现

在仓库根目录使用 Python 3.11。以下为 PowerShell 命令。

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run_tests.py
```

全新检出须先按[部署说明](docs/DEPLOYMENT.md)从随仓库提供的快照建库。固定路径无需模型密钥。混合路径需要环境变量 `DEEPSEEK_API_KEY` 和 `DEEPSEEK_MODEL=deepseek-flash`，程序不自动加载 .env。

```powershell
.\.venv\Scripts\python.exe run_app.py
```

打开 [本地工作台](http://127.0.0.1:8501)。本地完整版按单用户原型交付。[在线体验](https://disputepilot-ai.streamlit.app/)仅用于模拟案件。

## 验收边界

- **自动化** · 原有 90 项及新增 3 项路由测试，共 93 项通过。包含 Fake LLM、隔离数据库、越权调用、伪造事实、冲突、超时、审核失效、导出和页面测试。
- **独立真实联调** · deepseek-flash 与本地 RAG 实跑 DP1001、DP1003、DP1004，共 8 次模型请求、18,191 Token。正常案未审核被拒，测试审核后 ZIP 中 12 个文件哈希匹配。地址冲突转人工，模拟物流超时重试一次后退出。测试审核没有真人签核。可用 [verify_v12_live.py](verify_v12_live.py) 单独复验正常案，会产生模型用量及本地文件。
- **正式对照** · DP1001 待审、DP1002 补证、DP1003 地址冲突、DP1004 超时安全终止、DP1005 客服冲突、DP1006 范围外。实验与独立联调为不同批次，工具选择和用量分别统计。
- **未验证** · 真实交易接口、生产权限隔离、大样本稳定性与真人处理效率。未实现 Multi-Agent。

## 后续研究方向

1. **路由评测** · 现有确定性选路已通过本地测试，后续以更大样本比较误分风险和实际成本。
2. **异常状态恢复** · 研究中断后如何核验快照版本、剩余预算与恢复点。
3. **部分证据保留** · 将已校验事实保留到失败报告，同时继续阻断材料导出。

以上三项均未实现。
