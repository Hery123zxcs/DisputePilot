# DisputePilot 开发进度
**工作台 UI 更新（2026-12-08）：** 七页导航、业务卡片、真实执行进度、独立 Demo、审核导出与页面回归，见 [工作台说明与验收](docs/06_UI_Workbench.md)。

**当前版本：V1.1（2026-12-07）。** 当前实现、启动方式、49 项测试和真实模型导出记录见 [V1.1 实现与验收](docs/05_V1_1_Implementation.md)。以下内容是历史开发日志，旧状态与旧环境路径不代表当前版本。

推荐 Python 3.11 虚拟环境安装 `requirements.lock.txt`，执行 `python run_app.py`；隔离验收执行 `python run_tests.py`。真实模型单案验收：`python verify_v11_live.py`（会调用 API）。

---

当前是可运行的本地诊断骨架，不是完成的首版 Agent。

启动：在本目录执行 `powershell -ExecutionPolicy Bypass -File ./start.ps1`，浏览器打开 http://localhost:8501 。脚本为当前 Anaconda 环境补充 SQLite DLL 路径。
检查：先将 D:\anaconda3\Library\bin 加入 PATH，再执行 `python check.py`。

已实现：六案加载、范围/截止时间/退款/地址/运输状态检查、客服固定样本冲突提示、SQLite 历史记录、四标签页、符合分析 Schema 的诊断 JSON、无正文诊断 ZIP。
客服检查目前是字符串规则，尚不是模型语义分析。

未实现：真实 Function Calling、五工具执行器与重试预算、官方文档抓取及 Chroma 索引、事实支持校验、人工审核与申诉导出、完整附件恢复与哈希验证。当前环境未配置 DEEPSEEK_API_KEY，未安装 ChromaDB。不能将这些缺口全部归因于凭据：应用代码仍需继续开发。

check.py 仅验证六案诊断状态、Schema、数据库读取和 ZIP 不含正文；完整 34 项验收仍为 NOT_RUN，见 evaluation/acceptance_results.csv。DP1001 因缺少真实规则索引不会就绪。没有正常申诉包或真实调用 trace。

## 第二轮进度
已新增 src/tools.py（五工具白名单、参数 Schema、案件关联、平台隔离、12 次预算）、src/llm_client.py（DeepSeek HTTP 适配）、src/orchestrator.py（8 轮收集循环、工具结果回传、瞬时错误重试一次）。循环目前只返回未校验候选，没有接入页面或导出。
`python -m unittest test_tools -v`：6 项工具单元测试通过。调用循环尚未验收，真实调用未执行。请在启动进程的环境中配置 DEEPSEEK_API_KEY 与 DEEPSEEK_MODEL；.env.example 只作示例，程序不会自动加载 .env。

## 第三轮进度
恢复并验证全部 23 份原始模拟附件；新增 evidence.py 的路径、大小、SHA-256 与 SIMULATED 标记检查。
新增 ingest_policies.py 和 src/rag.py：来源白名单、章节提取、分块、快照清单与 Chroma 平台过滤。尚未成功建库，不代表 RAG 已验收。Chroma 安装进程仍未完成，当前解释器无法导入。
`python -m unittest discover -s . -p "test_*.py" -v`：9 项测试通过，新增同轮多个 tool_call_id 回传、范围外零调用与全部附件检查。使用 Fake 客户端的测试不是 DeepSeek 真实 trace。
人工审核、事实支持验证、申诉包导出和页面接入尚未完成。完整验收 CSV 未改成通过。

## 第四轮进度
新增 src/analysis.py：JSON Schema、案件/run 绑定、精确字段值与原文区间校验、规则引用匹配。当前仅允许精确事实表述，不支持自由英文语义改写，不能视为最终正文生成器。
新增 src/exporter.py：持久化审核指纹、正文/分析/来源/附件/规则变更失效检查，以及附完整模拟证据和 manifest 的诊断包。尚未提供申诉 ZIP 的最终业务闸门，不应将审核辅助函数单独当成可导出许可。
页面已接入真实模型证据收集按钮；候选仅标记 collected_unvalidated，不当作已就绪正文。未配置凭据时明确报错。
14 项单元测试通过；Streamlit AppTest 初始页面渲染通过。尚无真实 DeepSeek trace。
依赖问题确认：先前下载包含 cp311 二进制，无法被当前 Python 3.9 使用。正在工作区重新下载兼容版本；不将旧下载目录加入启动路径。

## 当前状态（第五轮，以本节为准）
- 21 项单元测试通过：新覆盖过期、退款未知、地址未知/冲突、缺签收时间、规则缺失和直接调用导出的阻断。
- 已新增申诉 ZIP 服务端导出函数：重检业务闸门、事实、真实索引引用、审核指纹，再按版本号生成 ZIP。但正常申诉导出尚未端到端验收；页面还没有接入完整审核导出流程。
- 模型收集状态和工具摘要已持久化至 SQLite，重启后可按案件恢复；未运行真实模型请求。
- Chroma 0.5.23 在 work/venv39 + work/deps39 的隔离 Python 3.9 环境成功导入。初始系统环境仍不应混用这些依赖。
- 官方建库实测失败：访问 Shopify 时代理 TLS 握手失败（ProxyError / SSLEOFError）。索引仍不可用；未用手写政策替代。
- DEEPSEEK_API_KEY 和 DEEPSEEK_MODEL 在本次检查的进程及 Windows 用户变量中均未配置。
- 英文生成仍是严格精确事实校验原型，不满足完整正式正文需求。34 项固定验收未通过，不应发布为完成版。

## 第六轮配置验证
已在 Windows 用户变量确认 DeepSeek 密钥存在；去除首尾空白后，官方 /models 接口请求成功，返回 deepseek-flash 和 deepseek-v4-pro。程序已增加首尾空白处理和 Windows 用户变量读取。未将密钥写入源码或日志。
此次测试用进程变量选择 deepseek-flash；未持久修改用户模型设置。用户仍可在 DEEPSEEK_MODEL 中指定模型。

## 本轮：规则抓取、审核页面与集成测试
- 系统 curl 可抓取 Stripe 页面（HTTP 200）；Shopify 仍返回 HTTP 403。
- 已经网页读取工具核实并保存 S1/S2/S3 的有限原文摘录，明确不是完整规则库；有限摘录模式禁止申诉导出。
- 新增证据预览、审核人、major 逐项确认、编辑失效与生成材料包页面。当前正文仍是精确事实预览，非正式英文申诉生成器。
- 新增六案流程与审核修改集成测试，共 23 项测试通过。集成测试用 TEST 规则替身，不算真实 RAG 或真实端到端验收。
- 测试数据库可通过 DISPUTEPILOT_TEST_DB 隔离；测试替身运行已从业务数据库移除。
- 默认本地嵌入模型约 79 MB，网络下载过慢，尚未通过哈希校验。真实向量检索和正常申诉包端到端验收仍未通过。

## 最新本地验收（以此节为准）
28 项自动测试通过，包括 Streamlit 页面操作：选择案件 → 生成预览 → 逐项确认缺口 → 保存审核 → 生成 ZIP → 切换至运输中案件后不可审核导出。导出清单逐文件校验大小和 SHA-256，版本递增测试通过。

这些页面与导出测试使用明确的 TEST 检索替身，不是官方规则 RAG 端到端验收。真实 DeepSeek 之前已成功调用四个业务工具，完整模型分析仍未完成。

剩余阻碍：官方模型分段下载缺 421919 字节；Shopify 直接抓取 HTTP 403；新增联网动作的自动审批因工作区额度耗尽而未能执行。完整官方语料、真实检索、正式英文生成和完整端到端验收未通过。

验收记录：evaluation/local_test_report.json。原 34 项验收清单不改成通过。正常申诉包尚无真实端到端样例。

本地测试建议：设置 DISPUTEPILOT_TEST_DB 指向临时 SQLite 文件，再运行 `python -m unittest discover -s . -p "test_*.py" -q`，避免把测试替身写入演示数据库。

## 最新真实集成结果
模型下载已完成（83178821 字节），官方 SHA-256 校验通过。Chroma 0.5.23 已真实建立 3 条官方短摘录索引；Shopify 查询命中 1 条、Stripe 命中 2 条，平台隔离通过。语料仍是有限摘录，不是完整官方相关章节。

DeepSeek + 四个业务工具 + 真实 Chroma 规则工具收集已成功运行，6 次工具尝试后状态 collected_unvalidated，无调用错误。完整 assistant/tool 协议记录见 evaluation/deepseek_rag_actual.json；真实检索样例见 evaluation/rag_actual.json。这不等于最终分析或申诉导出通过。

28 项自动测试再次通过。实际 RAG 预览验证：有限语料显示 critical 缺口，状态 needs_evidence，无正文。Shopify 直接抓取仍 HTTP 403；正式英文生成与全量 34 项验收仍未完成。之前的审批额度与模型下载阻碍本轮已解除。

## 最新验收：Shopify 正文入口与真实导出
已成功通过官方 Markdown 入口获取约 35 KB 原文：
https://help.shopify.com/en/manual/payments/chargebacks/chargeback-process.md
保存原始正文、URL、章节、UTC 获取日期及 SHA-256，并从中提取完整 Physical products 证据子章节。当前活动索引覆盖 Shopify Payments；Stripe 不在本次完整正文索引中，不会跨平台套用。

真实 Chroma 检索 → 英文模板草稿 → 审核记录 → 申诉 ZIP 已实际通过；ZIP 包含模拟附件、来源快照与哈希清单。测试审核人明确为 AUTOMATED_ACCEPTANCE_TEST，不冒充用户的人工审核。人工审核页面及切换隔离通过 AppTest；用户实际签核仍须在页面自行完成。

英文草稿采用受控事实模板，不是模型自由撰写。原 DeepSeek 真实收集记录仍单独保存；不要将模板验收宣称为模型最终分析验收。

人工导入（从官方页面复制完整相关章节为 UTF-8 文本，保留标题）：
```powershell
python import_policy.py --file "官方正文.txt" --url "https://help.shopify.com/en/manual/payments/chargebacks/chargeback-process" --section "Product not received / Physical products" --retrieved-at "2026-12-01T08:00:00Z" --reviewer "实际核对人" --attest-complete --build
```
日期应填写真实获取时间。默认记录 manual / human_attested；人工声明不是自动抓取的真实性证明。必须核对官方原文，不接受搜索摘要。URL 仅接受配置的 Shopify 官方页面；缺元数据、缺人工确认或哈希不符会拒绝。
当前机器建库需使用隔离环境：从工作区根目录设置 PYTHONPATH=work/deps39 的绝对路径，并以 work/venv39/Scripts/python.exe 运行上述脚本（脚本路径 outputs/DisputePilot/import_policy.py）。

最新完整回归：32 项本地测试通过。真实导出报告 evaluation/actual_export_report.json；其中 appeal_file 指向正常 ZIP。异常诊断包 evaluation/DP1002_actual_diagnostic.zip。这不等于原 34 项 P0 全部通过。

## 2026-12-02 复测
应用已重新在 http://127.0.0.1:8501 启动。发现并修复规则进程冷启动触发 10 秒查询超时的问题：改为持久隔离进程，冷启动最多 60 秒单独显示，正式查询仍限制 10 秒。启动器也已补齐 Conda DLL 路径。
真实官方规则检索与正常 ZIP 导出重新通过；本次文件记录于 evaluation/actual_export_report.json，审核账号仍明确为 AUTOMATED_ACCEPTANCE_TEST。DP1002 仅诊断输出通过。35 项回归测试通过。原 34 条验收依然存在失败和未测，不能将本次成功描述为全部 P0 完成。
