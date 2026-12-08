"""One paid model run, real tools/RAG, isolated DB and explicitly fixed fixture time."""
import os,json,tempfile,zipfile,io,hashlib
from pathlib import Path
from src.core import ROOT,load
from src.agent import run_agent,SCHEMA
from src.rag import search
from src.rag_service import warmup,stop
from src.llm_client import DeepSeekClient
from src.exporter import save_review,appeal_package
from src.tasks import get

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='disputepilot-live-test-') as folder:
        os.environ['DISPUTEPILOT_TEST_DB']=str(Path(folder)/'live.sqlite3')
        os.environ['DISPUTEPILOT_TEST_TIME']='2026-12-01T08:00:00Z'
        (ROOT/'contracts/agent_output.schema.json').write_text(json.dumps(SCHEMA,indent=2),encoding='utf-8')
        warm=warmup()
        state,a,hits,payload=run_agent(load()[0],DeepSeekClient(),search)
        evidence=dict(status=state,task_id=a['run_id'],test_clock=os.environ['DISPUTEPILOT_TEST_TIME'],
            reviewer='AUTOMATED_V11_LIVE_ACCEPTANCE',warmup_seconds=warm,analysis=a,payload=payload,export=None)
        if state=='ready_for_review':
            draft=payload['report']['appeal_draft']
            save_review(load()[0],a,draft,hits,'AUTOMATED_V11_LIVE_ACCEPTANCE',[i['issue_id'] for i in a['issues'] if i['severity']=='major'])
            name,data=appeal_package(load()[0],a,draft,hits)
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                for entry in json.loads(z.read('evidence_manifest.json')):
                    assert hashlib.sha256(z.read(entry['path'])).hexdigest()==entry['sha256']
            (ROOT/'evaluation'/name).write_bytes(data)
            evidence.update(export=name,status=get(a['run_id'])['status'])
        (ROOT/'evaluation/v11_live_results.json').write_text(json.dumps(evidence,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps({k:evidence[k] for k in ['status','task_id','export']}))
        stop()
