"""One execution ledger, structured detail and exact persisted-record download."""
import json
from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
from .observability import source_of,historical_timeline,cached_tokens,accumulated,export_record

LABELS={'decision':'准备本轮 LLM 请求','llm_end':'LLM 请求返回','tool_start':'工具调用开始','tool_end':'工具调用返回','validation':'校验模型输出','action':'控制器下一步','task_end':'任务结束','workflow_start':'固定流程开始','workflow_end':'固定流程结束'}
FIELDS={'order_id':'订单编号','tracking_number':'运单号','query':'检索问题','platform':'支付平台','ok':'成功','data':'返回数据','records':'记录','error':'错误','code':'错误代码','message':'说明','retryable':'可重试','evidence_ids':'证据编号','tool_call_id':'调用编号','run_id':'任务编号'}
def value(v): return '未知' if v is None else str(v)
def display_time(v):
    if not v: return '未记录'
    try: return datetime.fromisoformat(v.replace('Z','+00:00')).astimezone(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]
    except (ValueError,TypeError): return '未记录'

def structured(data):
    if isinstance(data,dict):
        scalar=[{'字段':FIELDS.get(k,k),'值':value(v)} for k,v in data.items() if not isinstance(v,(dict,list))]
        if scalar: st.dataframe(scalar,hide_index=True,width='stretch')
        for k,v in data.items():
            if isinstance(v,(dict,list)):
                st.caption(FIELDS.get(k,k)); structured(v)
    elif isinstance(data,list):
        if not data: st.caption('空列表（实际返回）')
        elif all(not isinstance(v,(dict,list)) for v in data): st.text('\n'.join(str(v) for v in data))
        else:
            for i,v in enumerate(data):
                with st.expander(f'记录 {i+1}'): structured(v)
    else: st.text(value(data))

def render_timeline(events):
    LABELS.update(preflight='Workflow 预检',workflow_check='Workflow 证据检查')
    if not events: st.info('没有可显示的执行事件。旧任务缺失的调用过程不会补写。'); return
    rows=[]
    for i,e in enumerate(events):
        m=e.get('metrics') or {}; u=m.get('usage') or {}
        rows.append({'顺序':i+1,'北京时间':display_time(e.get('at')),'轮次':e.get('round'),'事件':LABELS.get(e['kind'],e['kind']),'工具':e.get('tool') or '—','状态':('成功' if e.get('ok') else '失败') if 'ok' in e else e.get('status','已记录'),'耗时 / ms':m.get('elapsed_ms') if e['kind']=='llm_end' else e.get('elapsed_ms'),'输入 Token':u.get('prompt_tokens'),'输出 Token':u.get('completion_tokens'),'缓存命中 Token':cached_tokens(u),'下一步':e.get('next_action') or '—'})
    st.dataframe(rows,hide_index=True,width='stretch')
    st.caption('“下一步”为已记录的协议动作或控制器动作，不是模型隐藏思维过程；空字段表示未记录或不适用。')
    for i,e in enumerate(events):
        if e['kind'] not in ['llm_end','tool_end','tool_start']: continue
        with st.expander(f"{i+1:02d} · {LABELS[e['kind']]}"+(' · '+e['tool'] if e.get('tool') else '')):
            if e['kind']=='llm_end':
                m=e.get('metrics') or {}
                st.caption('实际返回模型：'+value(m.get('response_model'))+' · 请求模型：'+value(m.get('requested_model',m.get('model'))))
                st.caption('请求开始：'+display_time(m.get('started_at'))+' · 请求结束：'+display_time(m.get('finished_at')))
                if e.get('error'): st.error(e['error'])
                response=e.get('response') or {}
                for call in response.get('tool_calls') or []:
                    f=call['function']; st.write('**模型选择工具：** '+f['name']); st.caption('调用编号：'+call['id'])
                    try: args=json.loads(f['arguments'])
                    except (ValueError,TypeError): args=f['arguments']
                    structured(args)
                if response.get('content'):
                    st.caption('模型实际返回内容（公开响应，不含隐藏推理）')
                    try: structured(json.loads(response['content']))
                    except (ValueError,TypeError): st.text(response['content'])
                if not response: st.caption('该记录没有保存模型响应内容。')
            else:
                if 'arguments' in e: st.caption('调用参数'); structured(e['arguments'])
                if 'result' in e: st.caption('工具实际返回'); structured(e['result'])
                elif e['kind']=='tool_end': st.caption('历史记录没有保存完整返回结果。')

def render_execution(task,is_current=False):
    p=task.get('payload',{}); ex=p.get('execution',{}); ledger=historical_timeline(p)
    st.subheader('任务执行记录')
    st.write('**记录类型：** '+('本会话本次执行' if is_current else '历史执行记录')+' · '+source_of(task))
    st.caption('任务编号：'+task['task_id'])
    architecture=ex.get('architecture') or task.get('mode')
    st.write('**实际执行架构：** '+{'single_agent':'Single Agent','workflow':'固定 Workflow','workflow_single_agent':'Workflow + Single Agent'}.get(architecture,'未记录'))
    flow=p.get('workflow')
    if flow:
        stages={'preflight':'Workflow 预检','evidence_collection':'Agent 取证','evidence_validation':'Workflow 证据校验','human_review':'人工审核','exported':'已导出'}
        st.write('当前阶段 · '+stages.get(flow['stage'],flow['stage']))
        names={'scope':'争议类型','physical':'实物商品','ownership':'订单归属','deadline':'截止时间','refund':'退款状态'}
        st.caption(' · '.join(names.get(k,k)+(' ✓' if v else ' 未通过') for k,v in flow['required_checks'].items()))
        st.write('证据缺口 · '+('、'.join(flow['missing_evidence']) or '未记录缺口'))
        labels={'not_applicable':'不适用','not_queried':'未查询','missing':'缺失','empty':'查询为空','failed':'失败','available':'已取得'}
        st.caption(' · '.join(name+' '+labels.get(v,v) for name,v in flow.get('tool_status',{}).items()))
        st.write('冲突提醒 · '+('、'.join(flow['conflicting_evidence']) or '未记录冲突'))
        st.caption('人工审核必需 · '+('已审核' if task['status'] in ('reviewed','exported') else '未审核，禁止导出申诉包'))
        for t in p.get('telemetry',{}).get('tools',[]):
            if t.get('retry'): st.caption(f"重试 {t['retry']} · {t['tool']} · "+('成功' if t['ok'] else '失败'))
    st.write('**任务状态：** '+task['status'])
    metrics=p.get('telemetry',{})
    llms=metrics.get('llm_requests') or [e.get('metrics',{}) for e in ledger if e['kind']=='llm_end']
    models=list(dict.fromkeys(m.get('response_model') or m.get('model') for m in llms if m.get('response_model') or m.get('model')))
    st.write('**实际调用模型：** '+(' / '.join(models) if models else ('不调用模型' if architecture=='workflow' else '尚未返回 / 未记录')))
    st.caption('开始：'+display_time(ex.get('started_at'))+'  ·  结束：'+display_time(ex.get('finished_at'))+'（北京时间；不使用 Demo 测试时钟）')
    if 'timeline' not in p:
        st.warning('旧记录缺少完整时间线。仅展示已保存协议及用量；不能恢复准确事件时间、遗漏的重试或下一步动作。')
        if not p.get('protocol_trace'): st.caption('没有协议顺序：下面按原记录类型分组，不代表 LLM 与工具的实际先后顺序。')
    if p.get('error'): st.error('任务失败原因：'+p['error']+'。未切换为 Mock 或固定 Workflow 结果。')
    cols=st.columns(4)
    cols[0].metric('累计输入 Token',value(metrics.get('input_tokens',accumulated(llms,'prompt_tokens'))))
    cols[1].metric('累计输出 Token',value(metrics.get('output_tokens',accumulated(llms,'completion_tokens'))))
    cols[2].metric('累计缓存命中 Token',value(metrics.get('cache_hit_tokens',accumulated(llms,'cache'))))
    elapsed=metrics.get('total_elapsed_ms'); cols[3].metric('任务耗时',f'{elapsed/1000:.3f} 秒' if elapsed is not None else '未记录 / 执行中')
    cost=metrics.get('cost'); st.caption('累计 API 成本：'+(f"{cost['currency']} {cost['amount']}" if isinstance(cost,dict) else '未知（无已核实价格配置或用量不完整）'))
    render_timeline(ledger)
    st.download_button('下载完整任务执行记录 JSON',export_record(task),file_name=task['task_id']+'_execution.json',mime='application/json',key='execution_download_'+task['task_id'])
