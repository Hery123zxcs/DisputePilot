# 本地复现与 Streamlit Community Cloud 检查

## 公开演示版

1. 登录 [Streamlit Community Cloud](https://share.streamlit.io/)，选择 Create app，使用 GitHub 仓库 Hery123zxcs/DisputePilot 和 main 分支。
2. 入口填写 public_demo/app.py。高级设置选择 Python 3.11，Secrets 留空，不配置任何密钥。确认使用 [入口目录的依赖文件](../public_demo/requirements.txt)。[官方部署说明](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
3. 部署后检查 DP1001 进入待审、DP1004 展示安全终止、DP1006 无模型记录、历史轨迹及三张图。只有确认实际部署成功后才分享应用链接。

公开入口只读取仓库模拟数据、规则快照、实验报告和架构图。实时调用 preview(persist=False)，只在当前会话保留最近一次结果。基于平台和主题检索单个已批准的 Physical products 子章节，校验原始正文和章节的固定 SHA-256。快照缺失或校验失败时禁止正常草稿，回放独立可用。没有 Chroma、ONNX、嵌入下载与缓存，也没有真实模型入口。正式对照实验使用完整版向量索引，两者耗时不可直接比较。

## 本地完整版

以下向量建库流程仅供完整版使用。全新检出没有活动向量库。不要将根目录 app.py 作为公开入口。

## 在本地建立规则索引

先按 README 安装依赖。已有正常索引可跳过。以下 PowerShell 命令用于全新检出，调用现有 build_import 校验原始快照与正文哈希、生成 Chroma 集合并更新活动清单。首次使用需能下载 all-MiniLM-L6-v2，或预先准备可信模型缓存。

```powershell
@'
import json
from pathlib import Path
from src.policy_import import build_import
p=Path('data/policies')
r=json.loads((p/json.loads((p/'manifest.json').read_text())['documents'][0]['file']).with_suffix('.json').read_text(encoding='utf8'))
build_import(r)
from src.rag import search
print(len(search('physical product not received delivery evidence','shopify_payments')))
'@ | .\.venv\Scripts\python.exe -
```

临时副本中使用空 Chroma 目录、已缓存嵌入模型和已跟踪的快照，返回 1 条结果。未验证无缓存下载。当前清单仅覆盖 Shopify 实物商品子章节。不要用有限摘录或其他平台内容替代完整规则。

## 完整版迁移到受控私有环境的检查表（不适用于公开版）

|检查|当前状态与上线条件|
|---|---|
|入口|选择仓库根目录 app.py。run_app.py 绑定回环地址，仅用于本机|
|依赖|根目录 requirements.txt 供云端安装，建议选择 Python 3.11。Windows 3.11.9 环境 pip check 通过，Chroma 0.5.23、SQLite 3.45.1。仍须在目标 Linux 验证 NumPy、PyArrow、ONNX Runtime、Chroma 及 SQLite 兼容性和资源用量。详见 [官方依赖说明](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies)|
|索引阻碍|Git 排除 data/chroma 和 data/embedding。app.py 没有执行建库，预热只启动检索进程。必须先解决可信模型与索引的启动初始化、写权限和重启重建，再测冷启动、检索、导出。工作进程预热等待 60 秒，查询等待 10 秒|
|密钥|在 [Cloud Secrets](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management) 根层配置 DEEPSEEK_API_KEY 和 DEEPSEEK_MODEL，模型值为 deepseek-flash。使用 [根层环境变量映射](https://docs.streamlit.io/develop/concepts/connections/secrets-management)，不要放在命名分组中。Linux 不读取 Windows 注册表。未实测云端注入|
|隔离与费用|本地 SQLite 不提供跨实例一致性或可靠的云端持久化保证。公开前需验证访问授权、会话隔离、存储与调用配额。Demo 使用真实模型也会计费|

不要上传 secrets.toml、数据库、模型缓存、原始任务记录或导出包。不要在云端配置本地解释器路径或全局测试时间。
