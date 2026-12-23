"""Business presentation layer; all execution/export gates remain in src."""
import json,html
from datetime import datetime
from collections import defaultdict
from urllib.parse import urlparse
import streamlit as st
from .core import ROOT,load,latest,db
from .clock import now
from .workspace import workspace
from .tasks import get as get_task
from .workflow import preview,save_edited_order
from .exporter import save_review,appeal_package,diagnostic_package
from .agent import run_agent
from .llm_client import DeepSeekClient,setting
from .rag import search
from .rag_service import warmup

PAGES=['Dashboard','案件管理','证据中心','分析报告','申诉材料','系统设置']
STATUS={'pending':'待执行','running':'执行中','needs_evidence':'待补充证据','ready_for_review':'待人工审核','manual_review':'需人工介入','reviewed':'审核通过','exported':'已生成导出包','failed':'执行失败','timed_out':'执行超时','out_of_scope':'超出支持范围'}
TOOLS={'get_order':'核对订单','get_tracking':'查询物流','get_customer_messages':'读取客户沟通','get_store_policy':'核对购买政策','search_official_rules':'检索官方规则'}
RECOMMEND={'contest':'建议准备抗辩材料','accept_dispute':'建议接受争议，需人工决定','needs_evidence':'先补充证据','human_intervention':'请人工介入'}
NAMES={'DP1001':'签收确认 · 标准案件','DP1002':'运输途中 · 等待签收','DP1003':'投递地址 · 信息不一致','DP1004':'物流查询 · 服务异常','DP1005':'客户沟通 · 陈述冲突','DP1006':'数字商品 · 范围外案件'}

CSS='''<style>
.stApp {background:#fff;color:#17365D;font-family:Inter,"Segoe UI","Microsoft YaHei",sans-serif;}
[data-testid="stSidebar"] {background:var(--surface);color:var(--navy);border-right:1px solid var(--line);min-width:236px;max-width:236px;}
[data-testid="stSidebar"]>div:first-child {padding-top:1.5rem;}
.block-container {max-width:1600px;padding:2rem 3rem 4rem;}
header[data-testid="stHeader"] {background:transparent;}
[data-testid="stToolbar"] {display:none;}
h1 {font-size:30px!important;font-weight:650!important;letter-spacing:-.8px;padding-top:0!important;}
h2 {font-size:21px!important;font-weight:600!important;}
h3 {font-size:17px!important;font-weight:600!important;}
p,li,label {font-size:14px;line-height:1.65;}
div[data-testid="stMetric"] {border:1px solid var(--line);border-radius:12px;padding:19px 22px;background:var(--surface);min-height:112px;}
div[data-testid="stMetricValue"] {font-size:28px;font-weight:600;color:var(--navy);}
.stButton>button,.stDownloadButton>button {border-radius:7px;min-height:39px;font-size:13px;font-weight:550;border-color:#DCE3EC;box-shadow:none;}
button[kind="primary"] {background:#17365D;color:white;border:1px solid #17365D;}
.brand {font-size:21px;font-weight:750;color:#17365D;letter-spacing:-.6px;margin:0 0 3px;}
.brand span {background:#17365D;color:#fff;padding:4px 8px;border-radius:7px;margin-right:7px;font-size:17px;}
.eyebrow {font-size:11px;letter-spacing:1.8px;color:var(--muted);margin:25px 0 10px;}
.topline {display:flex;justify-content:space-between;color:var(--muted);font-size:12px;border-bottom:1px solid #DCE3EC;padding-bottom:16px;margin-bottom:26px;}
.pill {display:inline-block;padding:3px 9px;border-radius:5px;background:#eef3fa;color:#17365D;font-size:12px;}
.hero {background:var(--surface);border:1px solid #DCE3EC;border-radius:12px;padding:24px 28px;margin:20px 0 26px;}
.hero-title {font-size:18px;font-weight:600;color:#17365D;margin-bottom:6px;}
.hero p {color:var(--muted);margin:0;}
[data-testid="stSidebar"] [role="radiogroup"] {gap:6px;}
[data-testid="stSidebar"] [role="radiogroup"] label {padding:8px 10px;border-radius:7px;width:100%;}
[data-testid="stDataFrame"] {border:1px solid #DCE3EC;border-radius:9px;}
.stTextArea textarea {font-size:14px;line-height:1.8;}
.footer-note {border-top:1px solid #DCE3EC;padding-top:16px;margin-top:40px;color:var(--muted);font-size:12px;}
.st-key-mobile_nav {display:none;}
@media(max-width:800px) {.block-container {padding:1.4rem 1rem;} .topline{font-size:11px;} h1{font-size:25px!important;} .st-key-mobile_nav {display:block;}}

''' + (ROOT / 'src/theme.css').read_text(encoding='utf8') + '</style>'

def expired(item):
    try: return datetime.fromisoformat(item['case']['deadline_at'].replace('Z','+00:00'))<=now()
    except (ValueError,TypeError,KeyError): return True
def money(c): return f"{c['currency']} {c['amount_minor']/100:,.2f}"
def status_label(status): return STATUS.get(status,'未开始')
def navigate(page): st.session_state['navigation']=page
def mobile_navigate(): navigate(st.session_state['mobile_navigation'])
def set_debug(): st.session_state['debug_mode']=st.session_state['_debug_control']
def jump(label,page): st.button(label,on_click=navigate,args=(page,),width='stretch')
def debug(value):
    if st.session_state.get('debug_mode',False):
        with st.expander('开发调试 · 原始数据',expanded=False): st.json(value)
def error_message(exc):
    code=str(exc)
    messages={'REVIEW_REQUIRED':'请先完成并保存人工审核。','REVIEWER_REQUIRED':'请填写审核人标签。','MAJOR_ACK_REQUIRED':'请逐项确认重要风险。','REVIEW_INVALIDATED':'材料已发生变化，请重新审核。','EDITED_DRAFT_REQUIRES_REVALIDATION':'正文已修改，请先校验并保存编辑。','INDEX_UNAVAILABLE':'官方规则索引暂不可用，请检查知识库。','INDEX_WARMUP_FAILED':'规则模型启动失败，请检查本地依赖与索引。'}
    st.error(messages.get(code,code if any('\u4e00'<=c<='\u9fff' for c in code) else '操作未通过校验。请核对证据、审核状态、截止时间或模型配置；详细错误可在开发调试模式查看。'))
    debug({'error':code})
def safe_link(label,url):
    if urlparse(url).scheme=='https' and urlparse(url).hostname in ['help.shopify.com','docs.stripe.com']: st.link_button(label,url)

def tasks():
    with db() as c:
        if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='tasks'").fetchone(): return []
        rows=c.execute('SELECT task_id,case_id,mode,status,payload,updated_at FROM tasks ORDER BY rowid DESC').fetchall()
    return [dict(id=r[0],case=r[1],mode=r[2],status=r[3],payload=json.loads(r[4]),updated=r[5]) for r in rows]

def table_cases(items):
    rows=[]
    for item in items:
        c=item['case']; result=latest(c['case_id'])
        rows.append({'案件':c['case_id'],'说明':NAMES.get(c['case_id'],'拒付争议'),'争议金额':money(c),'平台':'Shopify Payments' if c['payment_platform']=='shopify_payments' else 'Stripe','处理状态':status_label(result[0] if result else None),'截止日期':c['deadline_at'][:10] if c.get('deadline_at') else '未知','时效':'已过期' if expired(item) else '有效'})
    return rows

def selected_case(items):
    ids=[x['case']['case_id'] for x in items]
    if 'selected_case' not in st.session_state and st.session_state.get('active_case') in ids:
        st.session_state.selected_case=st.session_state.active_case
    selected=st.selectbox('选择案件',[x['case']['case_id'] for x in items],format_func=lambda x:f'{x}  ·  {NAMES.get(x,x)}',key='selected_case')
    st.session_state.active_case=selected
    item=next(x for x in items if x['case']['case_id']==selected)
    if expired(item): st.warning('案件已过截止时间或截止时间未知。已限制启动申诉分析、审核和申诉包导出；仍可查看历史报告与诊断材料。')
    return item

def open_case(cid):
    st.session_state['active_case']=cid
    navigate('案件管理')

def start_demo():
    st.session_state.workspace_choice='Demo 演示'
    st.session_state.intro_closed=True
    open_case('DP1001')

def overview(items):
    from .dashboard import dashboard
    st.title('Dashboard')
    if not st.session_state.get('intro_closed'):
        with st.container(border=True):
            st.markdown('**从订单到可审核的申诉材料**　·　核对实物未收货争议的证据，识别风险，整理英文草稿。')
            st.caption('选择案件 → 核验证据 → 开始分析 → 人工审核 → 导出材料。仅使用模拟数据，不会提交申诉。')
            a,b=st.columns([3,1])
            a.button('体验正常案件 · DP1001',on_click=start_demo,type='primary')
            if b.button('收起引导'):
                st.session_state.intro_closed=True
                st.rerun()
    rows=table_cases(items)
    dashboard(items,[(latest(x['case']['case_id']) or (None,))[0] for x in items],tasks())
    st.subheader('最近案件')
    st.caption('案件编号　 /　 案件说明　 /　 争议金额　 /　 处理状态　 /　 时效')
    with st.container(border=True):
        for x,row in sorted(zip(items,rows),key=lambda pair:pair[0]['case']['opened_at'],reverse=True):
            cols=st.columns([1,2,1.3,1.3,1.2,1])
            cid=row['案件']
            for col,v in zip(cols,[cid,row['说明'],row['争议金额'],row['处理状态'],row['时效']]):
                col.write(v)
            cols[-1].button('查看 →',key='open_'+cid,on_click=open_case,args=(cid,))

def case_page(items):
    st.title('案件管理'); st.caption('统一查看争议金额、时效与处理进展。')
    a,b=st.columns([3,1]); keyword=a.text_input('搜索案件','',placeholder='输入案件编号或说明'); time_filter=b.selectbox('时效筛选',['全部','有效','已过期'])
    rows=[r for r in table_cases(items) if (not keyword or keyword.lower() in (r['案件']+r['说明']).lower()) and (time_filter=='全部' or r['时效']==time_filter)]
    st.dataframe(rows,hide_index=True,width='stretch') if rows else st.info('没有符合筛选条件的案件。')
    st.subheader('案件详情'); item=selected_case(items); c=item['case']; o=item['order']
    a,b,d=st.columns(3); a.metric('争议金额',money(c)); b.metric('订单',c['order_id']); d.metric('截止日期',(c.get('deadline_at') or '未知')[:10])
    with st.container(border=True):
        st.write('**争议类型：** 商品未收到' if c['reason']=='product_not_received' else '**争议类型：** '+c['reason']); st.write('**商户：** '+c['merchant_id'])
        st.write('**收货地址：** '+', '.join(str(v) for v in o.get('shipping_address',{}).values())); st.write('**物流单号：** '+o.get('tracking_number','暂无'))
        st.write('**退款金额：** '+('未知' if o.get('refund_amount_minor') is None else f"{o['currency']} {o['refund_amount_minor']/100:,.2f}"))
    st.subheader('订单及物流证据')
    tracking=item.get('tracking') or {}
    if tracking.get('events'): st.table([{'时间':e['at'],'状态':e['status']} for e in tracking['events']])
    else: st.warning('没有物流事件，请核对承运商记录。')
    st.subheader('客户沟通记录')
    for msg in item.get('messages') or []:
        st.caption(msg['at']+' · '+msg['sender_role']); st.text(msg['body'])
    if not item.get('messages'): st.info('暂无沟通记录，不能推断买家未联系。')
    st.subheader('AI 证据分析')
    from .routing import execute,route
    path,reason=route(item)
    st.caption(reason)
    if path=='agent' and not (st.session_state.get('allow_model') and setting('DEEPSEEK_API_KEY') and setting('DEEPSEEK_MODEL')): st.info('补充调查未启用。此次将转人工，可在系统设置中授权本地模型。')
    if st.button('开始分析',type='primary',disabled=expired(item)):
        with st.spinner('核对原始材料和规则…'):
            try:
                client=DeepSeekClient if st.session_state.get('allow_model') and setting('DEEPSEEK_API_KEY') and setting('DEEPSEEK_MODEL') else None
                state,a,hits,payload=execute(item,search,client)
                st.session_state['rules_'+a['run_id']]=hits
            except (RuntimeError,ValueError) as exc:
                error_message(exc)
                return
    report_page(items,item)
    if st.session_state.get("debug_mode") and not latest(c["case_id"]): debug(item)

def timeline(trace):
    if not trace: st.caption('暂无工具调用记录。固定 Workflow 不产生 LLM 工具调用轨迹。'); return
    st.dataframe([{'步骤':i+1,'业务操作':TOOLS.get(t['tool'],t['tool']),'结果':'成功' if t['ok'] else '失败','耗时':f"{t['elapsed_ms']} ms",'重试次数':t.get('retry',0),'说明':t.get('error') or '已完成'} for i,t in enumerate(trace)],hide_index=True,width='stretch')

def workbench(items):
    from .llm_client import configuration_status
    from .ui_observability import render_execution,render_timeline
    from .observability import stamp,Recorder
    from .tasks import save as save_task
    import time
    st.title('Agent 工作台'); st.caption('只展示已记录的公开模型响应、工具结果与控制器动作。'); item=selected_case(items)
    config=configuration_status()
    with st.container(border=True):
        st.write('**当前服务进程读取 API Key：** '+('成功（密钥内容不显示）' if config['api_key_loaded'] else '未读取'))
        st.caption('配置来源：'+config['key_source']+' · 配置模型：'+(config['model'] or '未配置')+' · 读取成功不代表 API 鉴权已验证')
        mode=st.radio('执行架构',['固定 Workflow','Single Agent'],horizontal=True); st.caption('Multi-Agent · 尚未实现，不可选择。')
        st.write('固定 Workflow 不调用模型。' if mode=='固定 Workflow' else 'Workflow + Single Agent · 案件预检 → 自主取证 → 证据校验 → 人工审核')
        configured=config['api_key_loaded'] and bool(config['model'])
        start=st.button('启动分析任务',type='primary',disabled=expired(item) or (mode=='Single Agent' and not configured))
    panel=st.empty()
    if start:
        with st.status('正在准备规则知识库',expanded=True) as progress:
            notice=st.empty(); events=[]
            def event(e):
                events.append(e)
                notice.info('正在执行：'+{'decision':'Agent · LLM 请求','llm_end':'Agent · 接收模型响应','tool_start':'Agent · 调用工具','tool_end':'Agent · 接收工具结果','validation':'Workflow · 证据校验','action':'进入下一步'}.get(e['kind'],e['kind']))
                with panel.container(): render_timeline(events)
            try:
                from .routing import execute
                state,a,hits,payload=execute(item,search,DeepSeekClient,'agent' if mode=='Single Agent' else 'workflow',event)
                st.info(payload['routing']['reason'])
                st.session_state['rules_'+a['run_id']]=hits
                st.session_state['last_launched_task']=a['run_id']
                st.session_state['execution_selected']=a['run_id']
                progress.update(label='分析结束 · '+status_label(state),state='error' if state in ['failed','timed_out'] else 'complete',expanded=True); notice.empty()
                if payload.get('error'): st.error('任务失败：'+payload['error']+'。未切换模拟结果。')
            except (RuntimeError,ValueError) as exc:
                progress.update(label='任务未能完成',state='error'); st.error('启动或 API 调用失败：'+str(exc)+'。未切换模拟结果。')
    records=[r for r in tasks() if r['case']==item['case']['case_id']]
    if records:
        ids=[r['id'] for r in records]
        if st.session_state.get('execution_selected') not in ids: st.session_state['execution_selected']=ids[0]
        from .observability import source_of
        indexed={r['id']:r for r in records}
        selected=st.selectbox('任务记录',ids,key='execution_selected',format_func=lambda x:source_of(indexed[x])+' · '+status_label(indexed[x]['status'])+' · '+x[:12])
        task=get_task(selected)
        st.caption(task['payload'].get('routing',{}).get('reason',''))
        with panel.container(): render_execution(task,selected==st.session_state.get('last_launched_task'))
        jump('打开最近报告与审核 →','分析报告'); debug(task)
    else:
        result=latest(item['case']['case_id'])
        if result:
            state,a=result
            with panel.container(): render_execution({'task_id':a['run_id'],'mode':'unknown','status':state,'payload':{}},False)
        else: panel.info('此案件还没有执行记录。')

def report_page(items,item=None):
    if item is None:
        st.title(st.session_state.get('navigation','分析报告'))
        item=selected_case(items)
    result=latest(item['case']['case_id'])
    if not result:
        st.info('尚无分析结果。请在案件管理中选择案件并开始分析。')
        if st.session_state.get('navigation')!='案件管理': jump('查看案件','案件管理')
        return
    state,a=result; run=a['run_id']; task=get_task(run); payload=(task or {}).get('payload',{}); st.caption(('模型辅助取证' if payload.get('execution',{}).get('kind')=='real_llm' else '未使用实时模型')+' · '+payload.get('routing',{}).get('reason',''))
    if state=='failed' and payload.get('execution',{}).get('kind')=='real_llm' and payload.get('error')!='TIMEOUT':
        st.error('调查未完成。请核对服务连接、规则库及证据后重试，不可导出。')
    elif payload.get('error') and str(payload['error']).startswith(('MODEL_', 'INVALID_', 'FINAL_')):
        st.error('模型响应失败或未通过校验。请检查服务配置并重试，必要时转人工。')
    if state=='manual_review': st.warning('需人工复核。请核对地址、客户原文与签收凭证，解决冲突后再分析。')
    if state=='needs_evidence': st.warning('证据不足。请补齐物流签收或官方规则后重新分析。')
    if any(i['code']=='TIMEOUT' for i in a['issues']): st.error('物流查询失败。请向承运商确认后重试，勿提交。')
    state_box=st.empty()
    state_box.info('处理状态：'+status_label(state)+'  ·  '+RECOMMEND.get(payload.get('report',{}).get('recommended_action'),'请核对以下事实与问题后决定处理方式'))
    if st.session_state.get('navigation')=='申诉材料':
        tab2,tab1,tab3=st.tabs(['人工审核与材料导出','风险判断与依据','规则依据'])
    else:
        tab1,tab2,tab3=st.tabs(['风险判断与依据','人工审核与材料导出','规则依据'])
    refs=st.session_state.get('rules_'+run,a['rule_references'])
    with tab1:
        st.subheader('证据清单')
        st.dataframe([{'材料':{'ORDER':'订单记录','TRACKING':'物流记录','MESSAGES':'客户沟通'}.get(e['evidence_id'].split('-')[-1],'购买政策'),'大小':f"{e['size_bytes']:,} 字节",'证据编号':e['evidence_id'],'来源':'模拟附件'} for e in item['evidence_manifest']],hide_index=True,width='stretch')
        for issue in a['issues']:
            fn=st.error if issue['severity']=='critical' else st.warning if issue['severity']=='major' else st.info; fn(issue['description']+' · '+issue['next_action'])
        if not a['issues']: st.success('本次分析未发现阻断问题。仍需人工核对。')
        with st.expander('查看客户沟通原文'):
            for m in item.get('messages') or []: st.caption(m['at']+' · '+m['sender_role']); st.text(m['body'])
        with st.expander('查看物流时间线'): st.dataframe([{'物流状态':e['status'],'时间':e['at']} for e in (item.get('tracking') or {}).get('events',[])],hide_index=True,width='stretch')
        if st.session_state.get('navigation')=='案件管理': debug({'case':item,'analysis':a})
        else: debug(a)
    with tab2:
        if not a['response_blocks']: st.info('尚不满足草稿生成条件。请先处理缺失证据或冲突问题。')
        else:
            st.caption('正文使用已核验事实的英文模板。可调整段落顺序和空白；事实改写须重新提供来源。')
            body=st.text_area('申诉正文','\n\n'.join(b['text_en'] for b in a['response_blocks']),height=340,key='body_'+run)
            if st.button('校验并保存编辑',disabled=expired(item)):
                try: save_edited_order(item,a,body,refs); st.session_state['edit_notice']=True; st.rerun()
                except ValueError as exc: error_message(exc)
            if st.session_state.pop('edit_notice',False): st.success('编辑已保存，原审核已失效，请重新审核。')
            with st.container(border=True):
                st.subheader('人工审核'); label=st.text_input('审核人标签',key='reviewer_'+run)
                ack=[i['issue_id'] for i in a['issues'] if i['severity']=='major' and st.checkbox(i['description'],key='ack_'+run+i['issue_id'])]
                confirmed=st.checkbox('我已核对全部证据、风险与正文',key='confirm_'+run)
                if st.button('保存审核',type='primary',disabled=not confirmed or expired(item)):
                    try: save_review(item,a,body,refs,label,ack); state_box.info('处理状态：审核通过'); st.success('审核已保存。后续修改会使本次审核失效。')
                    except ValueError as exc: error_message(exc)
                if st.button('校验并生成材料包',disabled=expired(item)):
                    try:
                        name,data=appeal_package(item,a,body,refs); state_box.info('处理状态：已生成导出包'); st.download_button('下载材料包',data,name,mime='application/zip',type='primary'); st.success('材料包已生成。未向任何平台提交。')
                    except (ValueError,RuntimeError) as exc: error_message(exc)
    with tab3:
        if not refs: st.info('没有可用规则依据。')
        for r in refs:
            with st.container(border=True): st.write('**'+r['section']+'**'); st.caption(r['platform']+' · 获取日期 '+r['retrieved_at'][:10]); safe_link('查看官方原文',r['url']); st.caption('快照哈希：'+r['snapshot_sha256'])
    st.download_button('下载诊断材料（非申诉包）',diagnostic_package(item,a,payload.get('telemetry',{}).get('tools')),file_name=f'{item["case"]["case_id"]}_{run}_diagnostic.zip')

def knowledge():
    st.title('规则知识库'); st.caption('保留来源、适用范围和快照信息；检索结果不替代人工判断。'); manifest=json.loads((ROOT/'data/policies/manifest.json').read_text(encoding='utf-8'))
    st.info('当前有效覆盖：Shopify Payments · 实物商品未收到货。Stripe 完整规则尚未纳入当前索引。')
    for d in manifest['documents']:
        meta_path=(ROOT/'data/policies'/d['file']).with_suffix('.json'); meta=json.loads(meta_path.read_text(encoding='utf-8')) if meta_path.exists() else {}
        with st.container(border=True):
            st.subheader(meta.get('section','官方规则快照')); st.caption('获取日期：'+str(meta.get('retrieved_at','未记录'))[:10]+' · 来源方式：'+('人工导入并声明完整' if meta.get('method')=='manual' else '官方文档快照')); safe_link('打开官方来源',meta.get('original_url',meta.get('url','')))
            with st.expander('完整性与来源信息'): st.text('SHA-256: '+d['sha256']); st.text(meta.get('original_url',''))
    with st.form('rule_search'):
        query=st.text_input('检索官方规则',placeholder='例如：商品未收到，需提供哪些物流证据？')
        submitted=st.form_submit_button('检索规则',type='primary')
    if submitted:
        if not query.strip(): st.info('请输入需要检索的内容。'); return
        try:
            with st.spinner('检索规则中'): hits=search(query,'shopify_payments')
            if not hits: st.info('未找到匹配内容。')
            for r in hits:
                with st.container(border=True): st.write('**'+r['section']+'**'); st.text(r['text']); safe_link('官方原文',r['url'])
            debug(hits)
        except RuntimeError: st.error('规则索引暂不可用，请检查本地知识库。')
    debug(manifest)

def evaluation():
    st.title('评测分析'); st.caption('仅统计当前工作区的实际记录。未知值保留为空，不推算模型用量。')
    records=tasks(); agent=[r for r in records if r['mode']=='single_agent']; completed=[r for r in agent if r['status'] not in ['pending','running']]; success=sum(r['status'] in ['ready_for_review','reviewed','exported'] for r in completed)
    measured=[r['payload']['telemetry'] for r in agent if r['payload'].get('telemetry')]; cols=st.columns(4)
    cols[0].metric('记录任务',len(records)); cols[1].metric('Agent 就绪率',f'{success/len(completed):.0%}' if completed else '—'); cols[2].metric('已记录工具调用',sum(len(m.get('tools',[])) for m in measured)); cols[3].metric('成本记录覆盖',f"{sum(isinstance(m.get('cost'),dict) for m in measured)} / {len(measured)}")
    st.caption('就绪率 = 进入待审核、审核通过或已导出的 Agent 任务 / 已结束 Agent 任务；不是拒付胜诉率，安全阻断也会影响该指标。')
    if not records: st.info('尚无执行数据。请先运行任务，再查看实际指标。'); return
    rows=[]
    for r in records:
        m=r['payload'].get('telemetry',{}); cost=m.get('cost'); elapsed=m.get('total_elapsed_ms')
        rows.append({'案件':r['case'],'执行方式':'Single Agent' if r['mode']=='single_agent' else 'Workflow','状态':status_label(r['status']),'工具次数':len(m.get('tools',[])) if m else None,'输入 Token':m.get('input_tokens'),'输出 Token':m.get('output_tokens'),'耗时 / 秒':round(elapsed/1000,2) if elapsed is not None else None,'成本':f"{cost['currency']} {cost['amount']:.6f}" if isinstance(cost,dict) else '未知','任务编号':r['id']})
    st.dataframe(rows,hide_index=True,width='stretch'); st.caption('Workflow 暂无同口径耗时记录。模型费用不含人工审核与本地计算成本。架构效果对照评测尚未实现。'); debug(records)

def settings():
    st.title('系统设置')
    st.checkbox('允许本地补充调查使用已配置的付费模型',value=st.session_state.get('allow_model',False),key='model_consent')
    st.session_state.allow_model=st.session_state.model_consent
    if st.session_state.get('debug_mode'):
        st.subheader('模型配置'); st.write('**服务提供商：** DeepSeek'); st.write('**当前模型：** '+(setting('DEEPSEEK_MODEL') or '尚未配置')); st.write('**API 密钥：** '+('已配置（隐藏）' if setting('DEEPSEEK_API_KEY') else '尚未配置'))
        st.caption('读取进程或 Windows 用户环境变量 DEEPSEEK_API_KEY、DEEPSEEK_MODEL。此处为只读配置。')
    with st.container(border=True):
        st.subheader('业务安全限制'); st.write('只读工具 · 案件范围隔离 · 最多 8 轮决策 / 12 次工具调用 · 90 秒循环超时'); st.write('人工审核必需 · 附件及规则哈希校验 · 过期案件阻断 · 不自动提交或操作资金'); st.caption('审核人标签用于本地记录；尚无登录、角色权限或多租户认证。')
    with st.container(border=True):
        st.subheader('开发调试'); st.toggle('开发调试模式',key='_debug_control',value=st.session_state.get('debug_mode',False),on_change=set_debug); st.caption('开启后，相关页面才会显示可展开的原始数据。')

def evidence_page(items):
    st.title('证据中心')
    item=selected_case(items)
    st.table([{'附件':e['evidence_id'],'字节':e['size_bytes']} for e in item['evidence_manifest']])
    for m in item.get('messages') or []: st.text(m['body'])
    knowledge()

def experiment():
    st.markdown((ROOT/'evaluation/V1.2_ARCHITECTURE_COMPARISON.md').read_text(encoding='utf8'))

def main():
    st.set_page_config(page_title='DisputePilot · 争议处理工作台',page_icon='◈',layout='wide',initial_sidebar_state='expanded'); st.markdown(CSS,unsafe_allow_html=True)
    pages=PAGES+(['Agent 工作台','规则知识库','评测分析','架构实验'] if st.session_state.get('debug_mode') else [])
    with st.sidebar:
        st.markdown('<div class="brand"><span>◈</span>DisputePilot</div>',unsafe_allow_html=True); st.caption('争议处理 · AI 工作台')
        env=st.selectbox('工作区',['业务工作区','Demo 演示'],key='workspace_choice'); st.markdown('<div class="eyebrow">WORKSPACE</div>',unsafe_allow_html=True)
        page=st.radio('主导航',pages,key='navigation',label_visibility='collapsed'); st.divider(); st.caption('人工审核优先\n\n只读工具 · 不自动提交')
    demo=env=='Demo 演示'
    if st.session_state.get('_workspace')!=env:
        for key in list(st.session_state):
            if key.startswith(('rules_','body_','reviewer_','ack_','confirm_')): del st.session_state[key]
        st.session_state['_workspace']=env
    with workspace(demo):
        st.markdown(f'<div class="topline"><span>工作区 / {html.escape(page)}</span><span class="pill">'+('DEMO · 独立演示数据' if demo else '本地工作区 · 模拟业务数据')+'</span></div>',unsafe_allow_html=True)
        with st.container(key='mobile_nav'):
            st.session_state['mobile_navigation']=page
            st.selectbox('页面',pages,key='mobile_navigation',on_change=mobile_navigate)
        if demo: st.caption('演示时间固定为 2026-12-01 16:00（北京时间） · 独立案件副本与数据库 · 不改变历史案件。Single Agent 仍会调用真实 API。')
        items=load(); {'Dashboard':lambda:overview(items),'证据中心':lambda:evidence_page(items),'申诉材料':lambda:report_page(items),'架构实验':experiment,'案件管理':lambda:case_page(items),'Agent 工作台':lambda:workbench(items),'分析报告':lambda:report_page(items),'规则知识库':knowledge,'评测分析':evaluation,'系统设置':settings}[page]()
        st.markdown('<div class="footer-note">DisputePilot · Evidence-led decisions. Human-reviewed outcomes.</div>',unsafe_allow_html=True)

