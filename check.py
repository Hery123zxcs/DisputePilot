from src.core import *
import csv
now=datetime.datetime(2026,12,1,8,tzinfo=datetime.timezone.utc)
expected=['needs_evidence','needs_evidence','manual_review','failed','manual_review','out_of_scope']
for item,want in zip(load(),expected):
    state,a=analyze(item,now); assert state==want,(state,want)
    assert not a['response_blocks']
    assert latest(a['case_id'])[1]['run_id']==a['run_id']
    with zipfile.ZipFile(io.BytesIO(diagnostic(a))) as z: assert 'response.md' not in z.namelist()
(ROOT/'evaluation/sample_diagnostic.zip').write_bytes(diagnostic(a))
rows=list(csv.DictReader((ROOT/'evaluation/acceptance.csv').open(encoding='utf-8-sig')))
for row in rows: row['execution_status']='NOT_RUN'
with (ROOT/'evaluation/acceptance_results.csv').open('w',newline='',encoding='utf-8-sig') as f:
    w=csv.DictWriter(f,fieldnames=rows[0].keys()); w.writeheader(); w.writerows(rows)
print('PASS: six-case diagnostic states, schema, SQLite reload, diagnostic ZIP exclusion. Full acceptance: NOT_RUN.')
