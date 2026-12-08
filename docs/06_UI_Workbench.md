# DisputePilot 工作台 UI 更新

日期：2026-12-08。此次保留固定 Workflow、Agent 决策循环、工具安全检查、RAG、SQLite 与审核导出规则，主要改造表现层。

## 页面

1. 概览：案件数量、按币种统计的争议金额、有效待审核案件、过期数量。
2. 案件管理：关键词/时效筛选、订单及地址信息、退款金额和案件详情。
3. Agent 工作台：固定 Workflow / Single Agent 选择、真实执行状态和工具完成时间线。Multi-Agent 明确标注未实现，不可选择。
4. 证据报告：附件清单、问题/风险、客户原文、物流事件、处理建议、草稿、人工审核及 ZIP 导出。
5. 规则知识库：当前来源、覆盖范围、获取日期、原始 URL、哈希和真实检索。当前主要覆盖 Shopify 实物未收货；不声称已具备 Stripe 全规则。
6. 评测分析：从当前工作区 tasks 表读取实际记录；就绪率定义公开，Token/耗时/费用未知时保持未知，Workflow 没有的指标不填造值。
7. 系统设置：模型与密钥配置状态（不显示密钥）、安全限制、开发调试开关。模型配置为只读，沿用环境变量。

白底、深蓝、灰色分割线；统一按钮与卡片；桌面固定侧栏，窄屏增加页面切换器。默认无原始 JSON；调试开关开启后才提供折叠原始数据。

## Demo 与安全

左侧“工作区”可切换“业务工作区”和“Demo 演示”。Demo 案件是 `data/demo/cases.json` 的独立副本，执行记录在 `data/demo/app.sqlite3`。Demo 沿用样本编号与只读证据附件，但不修改历史案件与附件。

演示时钟固定为 2026-12-01 16:00（北京时间），使用 ContextVar 隔离到当前执行上下文，不修改进程环境变量或其他浏览器会话的业务时钟。后台只读调用继承该上下文。测试运行时 Demo 数据库也落在临时测试目录。

业务工作区仍使用实际时间，过期/截止时间未知的案件禁止启动申诉分析、审核和申诉包导出，仍可查看历史记录。原有服务端导出检查继续生效。Demo 的 Single Agent 仍使用真实 DeepSeek API，会产生实际用量。

编辑仍限于已验证段落顺序和空白；自由事实改写并未开放。审核标签仍是本地审计标签，不是账号登录认证。页面增加的实时观察回调不改变工具顺序、重试预算或安全判定。

## 实际验收

- 本轮 `run_tests.py`：57 项通过，0 失败，包括原业务回归、七页导航、隐藏 JSON、调试开关、工作区隔离、移动导航、调用事件与执行轨迹一致、过期禁用、草稿编辑审核导出。
- 干净环境依赖检查通过。发现 PyArrow 26 与当前 NumPy 1.26 不兼容，已固定为 PyArrow 19.0.1，并同步 requirements.lock.txt。
- 真实 Edge 浏览器执行 Demo Workflow，使用真实本地规则检索，修改段落顺序，填写明确的自动化审核标签，下载申诉 ZIP。
- 真实浏览器启动 Single Agent，真实 DeepSeek 请求返回工具调用和报告。不是录制轨迹，也没有用固定工具序列模拟界面进度。
- 桌面 1440px 与移动 390px 检查；移动页面无文档横向溢出。截图来自真实页面。
- 浏览器端审核为自动化测试操作，不冒充用户本人审核。原始记录、导出包、截图位于 `evaluation/ui/`；单测结果位于 `evaluation/ui/unit_results.json`。
- 浏览器检查前后 `data/cases.json` 和 `data/app.sqlite3` 的 SHA-256 一致，原案件与执行数据库未被 Demo 改写。

本次不宣称 Multi-Agent、跨架构质量评测、任意正文改写、账号权限或真实业务 API 已实现。评测页的就绪率不是拒付胜诉率。

## 修改范围

- 新增 `src/ui.py`：七个页面、视觉样式、业务信息转换、真实进度展示。
- 精简 `app.py` 为表现层入口。
- 新增 `src/workspace.py` 与 `data/demo/cases.json`，调整 `core.py` / `clock.py` 进行工作区隔离。
- `agent.py` / `orchestrator.py` 增加可选只读事件观察回调，并传播上下文；没有调整工具选择逻辑和预算。
- `run_app.py` 增加统一浅色主题与可选端口配置。
- `requirements.txt` / `requirements.lock.txt` 固定兼容 PyArrow；`requirements-dev.txt` 单独声明可选浏览器测试依赖。
- `test_ui_workbench.py` 新增页面与隔离回归；旧 `test_page.py` 场景迁移到新测试。

## 启动

当前预览使用 8503 端口，避免覆盖已有 8501 服务。以后在工作区根目录启动默认端口：

```powershell
cd "C:\Users\86182\Documents\Codex\2026-12-01\disputepilot-readme-md-docs-03-prd"
& ".\work\v11venv\Scripts\python.exe" ".\outputs\DisputePilot\run_app.py"
```

默认地址 http://127.0.0.1:8501 。端口已占用时先关闭旧服务，或在启动前设置 `$env:DISPUTEPILOT_PORT="8504"` 选择空闲端口。需要正常案件演示时在侧栏切换 Demo，无需设置全局测试时间。

```powershell
& ".\work\v11venv\Scripts\python.exe" ".\outputs\DisputePilot\run_tests.py"
```

全新电脑可在产品目录使用 Python 3.11 创建虚拟环境后安装 `requirements.lock.txt`。浏览器验收的 Playwright 仅为开发依赖，不是产品启动前提。
