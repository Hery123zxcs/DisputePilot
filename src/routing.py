"""Local routing. Public demo never imports a model client or uses this dispatcher."""
from .workflow import preflight, preview
from .core import analyze, db
from .tasks import save
from .observability import stamp, Recorder
from .agent import run_agent
from .evidence import verified_files
import json
import time


def route(item):
    checks = preflight(item, 'routing')['required_checks']
    if not checks['scope'] or not checks['physical']:
        return 'stop', '商品或争议类型超出支持范围'
    if not all(checks.values()):
        return 'stop', '归属、退款或截止时间校验未通过'
    try:
        verified_files(item)
    except (ValueError, OSError):
        return 'stop', '附件完整性校验失败'
    t = item.get('tracking')
    if t and t.get('tracking_number') != item['order'].get('tracking_number'):
        return 'stop', '物流单号与订单不一致'
    if item['case']['payment_platform'] != 'shopify_payments':
        return 'stop', '当前规则库没有覆盖该平台'
    _, analysis = analyze(item, persist=False)
    codes = {i['code'] for i in analysis['issues']}
    if codes & {'ADDRESS_MISMATCH','MESSAGE_CONFLICT','DELIVERY_DENIAL'}:
        return 'agent', '多来源证据存在矛盾，需要进一步调查'
    if not t or 'TIMEOUT' in codes:
        return 'workflow', '物流资料缺失或服务异常，先核对承运商记录'
    if 'IN_TRANSIT' in codes:
        return 'workflow', '商品在途，需要等待新的物流事件'
    if codes & {'ADDRESS_UNKNOWN','PURCHASE_POLICY_MISSING','NO_MESSAGES_RETURNED'}:
        return 'agent', '需要补查地址、政策或沟通记录'
    return 'workflow', '订单与物流记录可直接核验'


def execute(item, search, client=None, override=None, observer=None):
    start = time.monotonic()
    began = stamp()
    recorder = Recorder()
    recorder.add(dict(kind='workflow_start'))
    proposed, reason = route(item)
    chosen = proposed if proposed == 'stop' else override or proposed
    if chosen == 'agent' and client is None:
        chosen = 'stop'
        reason += '；模型服务未启用，请人工核查'
    if chosen == 'agent':
        state,a,hits,payload = run_agent(item,client(),search,on_event=observer)
    else:
        if chosen == 'stop':
            state,a = analyze(item,persist=False)
            if state != 'out_of_scope':
                state = a['disposition'] = 'manual_review'
            hits = []
            with db() as conn:
                conn.execute('INSERT INTO runs VALUES (?,?,?,?)',(a['run_id'],a['case_id'],state,json.dumps(a)))
        else:
            state,a,hits = preview(item,search)
        recorder.add(dict(kind='workflow_end',status=state,next_action=reason))
        payload = dict(execution=dict(kind='workflow' if chosen=='workflow' else 'preflight_only',
                       architecture='workflow',started_at=began,finished_at=stamp()),
                       timeline=recorder.events,
                       telemetry=dict(llm_requests=[],tools=[],total_elapsed_ms=round((time.monotonic()-start)*1000),
                                      input_tokens=None,output_tokens=None,cost=None))
    payload['routing'] = dict(proposed=proposed,selected=chosen,reason=reason,override=override)
    save(a['run_id'],a['case_id'],state,mode='single_agent' if chosen=='agent' else 'workflow',payload=payload)
    return state,a,hits,payload
