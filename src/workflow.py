"""Deterministic evidence preview. Explicitly separate from model analysis."""
import json
from .core import analyze,db
from .analysis import validate_analysis,render_fact
from .rules import appeal_gate

REF_KEYS=['source_id','chunk_id','platform','section','url','retrieved_at','snapshot_sha256']

def save_edited_order(item,analysis,body,rules):
    """Allow reordering verified paragraphs, not unverified factual rewrites."""
    from collections import Counter
    original=analysis['response_blocks']
    edited=[p.strip() for p in body.split('\n\n') if p.strip()]
    if Counter(edited)!=Counter(b['text_en'].strip() for b in original):
        raise ValueError('目前允许调整段落顺序与空白；新增或改写事实须先补充来源并重新分析。')
    import copy
    result=copy.deepcopy(analysis)
    by_text={b['text_en'].strip():b for b in original}
    result['response_blocks']=[by_text[p] for p in edited]
    validate_analysis(result,item,result['run_id'],rules)
    with db() as conn:
        conn.execute('UPDATE runs SET analysis=?,status=? WHERE id=?',(json.dumps(result,ensure_ascii=False),'ready_for_review',result['run_id']))
        conn.execute('CREATE TABLE IF NOT EXISTS reviews (run_id TEXT PRIMARY KEY, record TEXT)')
        conn.execute('DELETE FROM reviews WHERE run_id=?',(result['run_id'],))
    from .tasks import save,get
    task=get(result['run_id']); payload=task['payload'] if task else None
    if payload and payload.get('report'):
        payload.setdefault('original_agent_report',payload['report'].copy())
        payload['report']['appeal_draft']='\n\n'.join(b['text_en'] for b in result['response_blocks'])
        payload['report']['task_status']='ready_for_review'
    save(result['run_id'],result['case_id'],'ready_for_review',payload=payload)
    return result

def preflight(item,run_id):
    from datetime import datetime
    from .clock import now
    c,o=item['case'],item['order']
    try:
        valid=datetime.fromisoformat(c['deadline_at'].replace('Z','+00:00'))>now()
    except (KeyError,ValueError,AttributeError,TypeError):
        valid=False
    checks=dict(scope=c.get('reason')=='product_not_received',physical=c.get('product_type')=='physical',
        ownership=bool(c.get('case_id') and all(c.get(k) and c[k]==o.get(k) for k in ('merchant_id','order_id'))),
        deadline=valid,refund=type(o.get('refund_amount_minor')) is int and o['refund_amount_minor']==0)
    blocked='out_of_scope' if not checks['scope'] or not checks['physical'] else ('manual_review' if not all(checks.values()) else None)
    return dict(case_id=c['case_id'],run_id=run_id,architecture='workflow_single_agent',stage='preflight',
        required_checks=checks,completed_tools=[],missing_evidence=[],conflicting_evidence=[],
        agent_status='skipped' if blocked else 'pending',final_status=blocked or 'pending',human_review_required=True)

def preview(item,search,task_id=None,persist=True):
    state,a=analyze(item,task_id=task_id,persist=persist)
    if state=='out_of_scope': return state,a,[]
    try:
        hits=search('physical product not received delivery evidence',item['case']['payment_platform'])
    except Exception:
        return state,a,[]
    hits=[r for r in hits if r.get('platform')==item['case']['payment_platform']]
    if hits:
        a['issues']=[i for i in a['issues'] if i['code']!='INDEX_UNAVAILABLE']
        a['rule_references']=[{k:r[k] for k in REF_KEYS} for r in hits]
        if any(r.get('limited_excerpts') for r in hits):
            a['issues'].append(dict(issue_id='LIMITED_CORPUS',code='LIMITED_RULE_CORPUS',severity='critical',
                description='当前索引只有有限官方摘录，完整相关章节尚未就绪。',evidence_ids=[],next_action='补齐官方章节快照并重建索引'))
    fields=[('order','/order_id'),('order','/amount_minor'),('order','/currency'),('order','/refund_amount_minor'),('tracking','/status'),('tracking','/tracking_number')]
    if item['tracking']:
        fields += [('tracking',f'/events/{i}/at') for i,e in enumerate(item['tracking']['events'])]
        fields += [('tracking',f'/events/{i}/status') for i,e in enumerate(item['tracking']['events'])]
    from .analysis import pointer
    for key,locator in fields:
        if item[key] is None: continue
        value=pointer(item[key],locator)
        a['facts'].append(dict(fact_id='F'+str(len(a['facts'])+1),kind='structured_fact',
            claim=locator+' = '+json.dumps(value,ensure_ascii=False,sort_keys=True),
            supports=[dict(evidence_id=f"E-{a['case_id']}-{key.upper()}",locator=locator,quote=None,quote_start=None,quote_end=None)]))
    for index,message in enumerate(item['messages']):
        a['facts'].append(dict(fact_id='F'+str(len(a['facts'])+1),kind='semantic_claim',claim=message['body'],
            supports=[dict(evidence_id=f"E-{a['case_id']}-MESSAGES",locator=f'/{index}/body',quote=message['body'],quote_start=0,quote_end=len(message['body']))]))
    a['disposition']='eligible_for_draft'
    errors=appeal_gate(item,a,hits)
    if errors:
        a['disposition']='manual_review' if state=='manual_review' else 'needs_evidence'
        state=state if state in ['failed','manual_review'] else 'needs_evidence'
    else:
        a['response_blocks']=[dict(text_en=render_fact(f),fact_ids=[f['fact_id']]) for f in a['facts']]
        state='ready_for_review'
    a['summary_zh']='基于已核验事实的英文工作草稿；采用受控模板，不包含银行结果预测。'
    validate_analysis(a,item,a['run_id'],hits)
    if not persist: return state,a,hits
    with db() as conn:
        conn.execute('UPDATE runs SET status=?,analysis=? WHERE id=?',(state,json.dumps(a,ensure_ascii=False),a['run_id']))
    from .tasks import save
    save(a['run_id'],a['case_id'],state)
    return state,a,hits
