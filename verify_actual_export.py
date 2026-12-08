import json,sys,zipfile,io,hashlib
from src.core import ROOT,load
from src.rag import search
from src.workflow import preview
from src.exporter import save_review,appeal_package,diagnostic_package
item=load()[0]; state,a,hits=preview(item,search)
assert state=='ready_for_review', (state,a['issues'])
body='\n\n'.join(b['text_en'] for b in a['response_blocks'])
ack=[i['issue_id'] for i in a['issues'] if i['severity']=='major']
# Explicit automated acceptance label: this is not the user's personal review.
save_review(item,a,body,hits,'AUTOMATED_ACCEPTANCE_TEST',ack)
name,data=appeal_package(item,a,body,hits)
with zipfile.ZipFile(io.BytesIO(data)) as z:
 for e in json.loads(z.read('evidence_manifest.json')):
  assert hashlib.sha256(z.read(e['path'])).hexdigest()==e['sha256']
(ROOT/'evaluation'/name).write_bytes(data)
state2,a2,_=preview(load()[1],search)
assert state2=='needs_evidence' and not a2['response_blocks']
(ROOT/'evaluation/DP1002_actual_diagnostic.zip').write_bytes(diagnostic_package(load()[1],a2))
r=dict(normal_state=state,appeal_file=name,reviewer='AUTOMATED_ACCEPTANCE_TEST',real_rag=True,source='official .md full physical-products subsection',draft_method='validated deterministic English templates',diagnostic_state=state2)
(ROOT/'evaluation/actual_export_report.json').write_text(json.dumps(r,indent=2),encoding='utf-8')
print(json.dumps(r))
