"""Public entrypoint. No credentials, private database, uploads or live Agent."""
import json
import sys
import time
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from public_demo.snapshot import search
from src.core import load
from src.workflow import preview
from src.workspace import workspace

NAMES = dict(zip([f"DP100{i}" for i in range(1, 7)],
                 ["正常签收", "运输途中", "地址冲突", "物流超时", "客服陈述冲突", "数字商品"]))
LABEL = dict(ready_for_review="待人工审核", needs_evidence="等待补证",
             manual_review="转人工复核", failed="安全终止", out_of_scope="范围外")
TOOLS = dict(get_order="订单", get_tracking="物流", get_customer_messages="客服记录",
             search_official_rules="官方规则", get_store_policy="购买政策")


def live(item):
    from src.dashboard import dashboard
    st.header("Dashboard")
    st.caption("用 DP1001 核对签收证据并生成待审草稿。公开版仅演示模拟案件，不会提交申诉。")
    items=load()
    history=st.session_state.setdefault("demo_states",{})
    dashboard(items,[history.get(x["case"]["case_id"]) for x in items],st.session_state.get("demo_events",[]))
    st.subheader("实时执行 · 固定 Workflow")
    st.caption("业务时钟固定在 2026-12-01 08:00 UTC。按平台与争议范围匹配本地 Shopify 快照，不联网更新或执行向量检索。")
    if st.button("运行固定 Workflow", type="primary"):
        start = time.perf_counter()
        result = preview(item, search, persist=False)
        st.session_state.last = (result, (time.perf_counter() - start) * 1000)
        history[item["case"]["case_id"]]=result[0]
        from src.clock import now
        st.session_state.setdefault("demo_events",[]).append({"updated":now().isoformat()})
        st.rerun()
    if "last" not in st.session_state:
        st.info("选择左侧案件，运行后查看核验结果、证据缺口与可审核草稿。")
        return
    (state, a, hits), ms = st.session_state.last
    if a["case_id"] != item["case"]["case_id"]:
        return
    metrics([("处置", LABEL[state]), ("已列事实", len(a["facts"])), ("本次耗时", f"{ms:.1f} ms")])
    for issue in a["issues"]:
        st.warning(issue["description"])
    if hits:
        hit = hits[0]
        with st.expander("规则依据 · " + hit["section"]):
            st.write(hit["text"])
            st.caption("快照获取时间 " + hit["retrieved_at"])
            st.link_button("Shopify 官方来源", hit["url"])
    elif state != "out_of_scope":
        st.error("未取得已核验的适用规则，禁止生成正常材料。历史回放仍可查看。")
    if a["facts"]:
        with st.expander("查看来源与事实"):
            st.table([{"来源": f["supports"][0]["evidence_id"], "事实": f["claim"]} for f in a["facts"]])
    if a["response_blocks"]:
        st.subheader("英文草稿 · 未审核")
        st.text("\n\n".join(b["text_en"] for b in a["response_blocks"]))


def metrics(pairs):
    for col, (name, value) in zip(st.columns(len(pairs)), pairs):
        col.metric(name, value)


def replay(record):
    st.header("历史回放 · Workflow + Single Agent")
    st.info("来自 V1.2 正式实验的脱敏记录。模型与工具分列，按各自的实际顺序展示。这里不发起新请求。")
    metrics([("历史处置", LABEL[record["actual"]]), ("模型请求", record["llm_count"]),
             ("工具执行", record["tool_count"]), ("历史耗时", f"{record['elapsed_ms']} ms")])
    if not record["llm"]:
        st.write("预检已阻断范围外案件，无模型与工具调用。")
        return
    st.subheader("模型调用")
    st.table([{"轮次": i, "响应模型": e["response_model"], "耗时 ms": e["elapsed_ms"],
               "输入": e["usage"]["prompt_tokens"], "输出": e["usage"]["completion_tokens"],
               "缓存命中": e["usage"]["prompt_cache_hit_tokens"]}
              for i, e in enumerate(record["llm"], 1)])
    st.subheader("工具轨迹")
    st.table([{"顺序": i, "查询": TOOLS[e["tool"]], "工具": e["tool"],
               "结果": "成功" if e["ok"] else e["error"], "重试": e["retry"], "耗时 ms": e["elapsed_ms"]}
              for i, e in enumerate(record["tools"], 1)])


def comparison(data):
    st.header("架构对照 · 历史实验")
    st.caption("六案各运行一次。正式实验使用本地向量索引，不包含计数器异常的试跑。")
    rows = []
    for mode, name in [("workflow", "固定 Workflow"), ("workflow_single_agent", "混合架构")]:
        s = data["summary"][mode]
        rows.append({"架构": name, "符合预期": f"{s['match']}/6", "事实覆盖": f"{s['facts']}/{s['fact_slots']}",
                     "累计 ms": s["elapsed_ms"], "模型请求": s["llm_count"], "Token": s["total_tokens"]})
    st.table(rows)
    st.write("固定路径直接读取模拟数据，处置结果相同，累计耗时更短。混合路径在物流超时后少保留 5 条事实。小样本无法推断真实胜诉率。")
    st.markdown((ROOT / "evaluation/V1.2_ARCHITECTURE_COMPARISON.md").read_text(encoding="utf8").replace(
        "(V1.2_ARCHITECTURE_COMPARISON.json)", "(https://github.com/Hery123zxcs/DisputePilot/blob/main/evaluation/V1.2_ARCHITECTURE_COMPARISON.json)"))


def main():
    st.set_page_config(page_title="DisputePilot · 公开演示", layout="wide")
    st.markdown('<style>' + (ROOT / 'src/theme.css').read_text(encoding='utf8') + '</style>', unsafe_allow_html=True)
    st.sidebar.title("DisputePilot")
    st.sidebar.caption("V1.2  /  公开演示")
    page = st.sidebar.radio("工作台", ["实时 Workflow", "历史 Agent 回放", "实验结果", "架构图"])
    st.sidebar.info("仅模拟数据 · 不调用付费 API · 不开放审核、导出或提交")
    if page == "架构图":
        st.header("架构图 · V1.2 完整版")
        name = st.radio("视图", ["产品架构", "技术架构", "业务流程"], horizontal=True)
        file = {"产品架构": "product", "技术架构": "technical", "业务流程": "flow"}[name]
        st.image((ROOT / f"docs/{file}.svg").read_text(encoding="utf8"), width="stretch")
        return
    if page != "实验结果":
        cid = st.sidebar.selectbox("模拟案件", list(NAMES), format_func=lambda x: x + " · " + NAMES[x])
        st.caption(cid + "  /  " + NAMES[cid])
    if page == "实时 Workflow":
        with workspace(demo=True):
            live(next(x for x in load() if x["case"]["case_id"] == cid))
        return
    data = json.loads((ROOT / "evaluation/V1.2_ARCHITECTURE_COMPARISON.json").read_text(encoding="utf8"))
    if page == "实验结果":
        comparison(data)
    else:
        replay(next(r for r in data["runs"] if r["case"] == cid and r["mode"] == "workflow_single_agent"))


main()
