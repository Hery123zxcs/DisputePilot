from pathlib import Path
import os,sys
_dll = os.add_dll_directory(str(Path(sys.prefix)/"Library/bin")) if os.name == "nt" and (Path(sys.prefix)/"Library/bin").exists() else None
import json, sqlite3, uuid, datetime, hashlib, io, zipfile
ROOT=Path(__file__).resolve().parents[1]

class ClosingConnection(sqlite3.Connection):
    def __exit__(self,*args):
        try: return super().__exit__(*args)
        finally: self.close()
def load():
    from .workspace import cases
    return cases(ROOT)
def db():
    from .workspace import database_path
    c=sqlite3.connect(database_path(ROOT),factory=ClosingConnection)
    c.execute('CREATE TABLE IF NOT EXISTS runs (id TEXT PRIMARY KEY, case_id TEXT, status TEXT, analysis TEXT)')
    return c
def analyze(item, now=None, task_id=None,persist=True):
    from .clock import now as current_time
    now=now or current_time()
    c,o,t=item['case'],item['order'],item['tracking']
    issues=[]; state='needs_evidence'
    def issue(code,severity,description):
        issues.append(dict(issue_id=str(len(issues)+1),code=code,severity=severity,description=description,evidence_ids=[],next_action='核对来源并补证后重新分析'))
    if c['reason']!='product_not_received' or c['product_type']!='physical':
        state='out_of_scope'; issue('SCOPE','critical','不支持此案件范围')
    else:
        issue('INDEX_UNAVAILABLE','critical','官方规则索引尚未建立；禁止生成申诉正文')
        try: valid_deadline=datetime.datetime.fromisoformat(c['deadline_at'].replace('Z','+00:00'))>now
        except (KeyError,TypeError,ValueError,AttributeError): valid_deadline=False
        if not valid_deadline:
            state='manual_review'; issue('DEADLINE','critical','截止时间缺失或已过期')
        if o.get('refund_amount_minor')!=0:
            state='manual_review'; issue('REFUND','critical','退款金额非零或未知')
        if o['merchant_id']!=c['merchant_id'] or o['order_id']!=c['order_id']:
            state='manual_review'; issue('FORBIDDEN','critical','订单关联错误')
        if t:
            if t['status']!='delivered': issue('IN_TRANSIT','critical','尚未签收')
            address=t.get('delivery_address') or {}
            fields=['country','postal_code','street','unit']
            if any(k not in address for k in fields): issue('ADDRESS_UNKNOWN','critical','地址不可核验')
            elif any(str(address[k]).strip().casefold()!=str(o['shipping_address'].get(k,'')).strip().casefold() for k in fields):
                state='manual_review'; issue('ADDRESS_MISMATCH','critical','订单与投递地址冲突')
            if not t.get('photo_available') and not t.get('signature_available'): issue('NO_PHOTO_SIGNATURE','major','无签名或投递照片')
        if item['faults'].get('get_tracking'):
            state='failed'; issue('TIMEOUT','critical','模拟物流服务超时，重试情况见执行记录')
        texts=[m['body'].lower() for m in item.get('messages') or []]
        policy=item.get('store_policy')
        if not policy or policy.get('version')!=o.get('store_policy_version'):
            issue('PURCHASE_POLICY_MISSING','major','购买时关联政策缺失；不能声称买家已同意政策')
        if not texts:
            issue('NO_MESSAGES_RETURNED','minor','本次查询未发现客服记录；不代表买家从未联系客服')
        if t and t.get('status')=='delivered' and any('not received' in s for s in texts):
            issue('DELIVERY_DENIAL','major','物流标记签收，但买家否认收货；须核对原文与物流依据')
        if any('i received' in s for s in texts) and any('not received' in s for s in texts):
            state='manual_review'; issue('MESSAGE_CONFLICT','critical','存在确认与否认收货记录，需人工核对全部原文')
    a=dict(schema_version='1.0',case_id=c['case_id'],run_id=task_id or uuid.uuid4().hex,simulated=True,disposition=state if state in ['manual_review','out_of_scope'] else 'needs_evidence',summary_zh='本地确定性诊断；非真实 Agent 分析',facts=[],issues=issues,rule_references=[],response_blocks=[])
    import jsonschema
    jsonschema.validate(a,json.loads((ROOT/'contracts/analysis.schema.json').read_text(encoding='utf-8')))
    if not persist: return state,a
    with db() as conn: conn.execute('INSERT OR REPLACE INTO runs VALUES (?,?,?,?)',(a['run_id'],c['case_id'],state,json.dumps(a,ensure_ascii=False)))
    from .tasks import save
    save(a['run_id'],c['case_id'],state)
    return state,a
def latest(case_id):
    with db() as conn: row=conn.execute('SELECT status,analysis FROM runs WHERE case_id=? ORDER BY rowid DESC LIMIT 1',(case_id,)).fetchone()
    return (row[0],json.loads(row[1])) if row else None
def diagnostic(a):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('NOTICE.txt','SIMULATED — 不可作为就绪申诉包。未执行真实模型调用。')
        z.writestr('case_analysis.json',json.dumps(a,ensure_ascii=False,indent=2))
    return b.getvalue()

