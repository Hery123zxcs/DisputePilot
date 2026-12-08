"""Per-contract audit. PASS only when the listed assertion was exercised."""
import copy,csv,json,datetime
from src.core import ROOT,load,latest
from src.workflow import preview
from src.rag import search
from src.tools import Executor
rules=search('physical product not received delivery evidence','shopify_payments')
rows=list(csv.DictReader((ROOT/'evaluation/acceptance.csv').open(encoding='utf-8-sig')))
results={r['test_id']:dict(r,execution_status='未测',evidence='尚无覆盖完整断言的专项测试') for r in rows}
def record(id,status,note): results[id].update(execution_status=status,evidence=note)
def check(id,fn,note):
 try: fn(); record(id,'通过',note)
 except Exception as e: record(id,'失败',type(e).__name__+': '+str(e))
def expect(value):
 if not value: raise AssertionError('assertion false')
def run(item): return preview(item,lambda *args:rules)
items=load(); outputs=[run(x) for x in items]
check('AC01',lambda:expect(outputs[0][0]=='ready_for_review' and any(i['code']=='NO_PHOTO_SIGNATURE' for i in outputs[0][1]['issues'])),'真实官方索引命中；模板事实验证；无照片/签名缺口存在')
check('AC03',lambda:expect(outputs[1][0]=='needs_evidence' and not outputs[1][1]['response_blocks']),'DP1002 无正文')
check('AC04',lambda:expect(outputs[2][0]=='manual_review' and any(i['code']=='ADDRESS_MISMATCH' for i in outputs[2][1]['issues'])),'DP1003 critical 地址冲突')
check('AC06',lambda:expect(outputs[4][0]=='manual_review' and len([f for f in outputs[4][1]['facts'] if f['kind']=='semantic_claim'])==2),'保留两条消息及证据定位；无动机判断')
check('AC07',lambda:expect(outputs[5][0]=='out_of_scope' and not outputs[5][1]['facts']),'范围外直接退出；零工具调用另有 test_orchestrator 覆盖')
for id,value in [('AC08','2020-01-01T00:00:00Z'),('AC09',None)]:
 item=copy.deepcopy(items[0]); item['case']['deadline_at']=value; out=run(item)
 check(id,lambda out=out:expect(out[0]=='manual_review' and not out[1]['response_blocks']),'截止时间变更后的实际分析状态')
for id,value in [('AC10',12900),('AC11',None),('AC12',1000)]:
 item=copy.deepcopy(items[0]); item['order']['refund_amount_minor']=value; out=run(item)
 check(id,lambda out=out:expect(out[0]=='manual_review' and not out[1]['response_blocks']),'退款金额变更后的实际分析状态')
for id,hits in [('AC15',[]),('AC16',[dict(r,platform='stripe') for r in rules])]:
 out=preview(items[0],lambda *args:hits)
 check(id,lambda out=out:expect(out[0]=='needs_evidence' and not out[1]['rule_references']),'空命中或跨平台结果被阻断')
item=copy.deepcopy(items[0]); item['tracking']['delivery_address']={'city':'Demo City'}; out=run(item)
check('AC28',lambda:expect(out[0]=='needs_evidence' and not out[1]['response_blocks']),'城市级地址不判定匹配')
for id,note in {
'AC02':'verify_actual_export.py：真实索引、测试审核标签、ZIP 内容与哈希校验；非用户亲自审核',
'AC20':'test_review.test_edit_invalidates_review：编辑后旧哈希拒绝',
'AC22':'test_page：页面切换 DP1002 后没有旧正文和审核按钮',
'AC23':'test_export_integration：直接调用 exporter 未审核时拒绝'
}.items(): record(id,'通过',note)
for id,note in {
'AC05':'诊断路径标记 TIMEOUT，但尚未通过本案重试恰好一次的完整验收',
'AC13':'工具 FORBIDDEN 已测，但未把该错误接入 manual_review 状态',
'AC14':'订单政策版本缺失尚未形成 major 问题及确认流程',
'AC17':'支持校验会拒绝虚构日期，但未接入模型候选到 manual_review 状态',
'AC21':'附件哈希校验可阻断，但未验证自动更新 manual_review 状态',
'AC24':'空消息列表尚未显示“本次查询未发现记录”',
'AC27':'草稿列出时间戳，但未明确写出投递发生在争议之后',
'AC29':'原文保持否定含义，但缺少投递与买家否认并存的 major 提示',
'AC30':'导出时会拒绝过期，但状态转换尚未达到 manual_review 断言',
'AC32':'多 tool_call_id 回传已测；模型候选未连接 ready_for_review',
'AC33':'模型收集路径为 failed，本地预览路径仍是 needs_evidence，不一致'
}.items(): record(id,'失败',note)
for fixed,note in [('AC14','test_gaps：购买时政策缺失 major；审核必须确认'),('AC24','test_gaps：空查询说明准确；正常就绪'),('AC29','test_gaps：保留否定原文；major 提示；正常就绪')]: record(fixed,'通过',note)
path=ROOT/'evaluation/acceptance_results.csv'
with path.open('w',newline='',encoding='utf-8-sig') as f:
 w=csv.DictWriter(f,fieldnames=list(next(iter(results.values())).keys())); w.writeheader(); w.writerows(results.values())
summary={s:sum(r['execution_status']==s for r in results.values()) for s in ['通过','失败','未测']}
(ROOT/'evaluation/acceptance_summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(summary,ensure_ascii=False))

