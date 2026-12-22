"""One opt-in real model case. Isolated clock, DB, actual RAG and test review."""
import hashlib,io,json,os,tempfile,zipfile
from pathlib import Path
from src.core import ROOT,load
from src.agent import run_agent
from src.llm_client import DeepSeekClient
from src.rag import search
from src.rag_service import stop
from src.exporter import appeal_package,save_review
from src.tasks import get

def main():
    with tempfile.TemporaryDirectory() as folder:
        os.environ['DISPUTEPILOT_TEST_DB']=str(Path(folder)/'v12.sqlite3')
        os.environ['DISPUTEPILOT_TEST_TIME']='2026-12-01T08:00:00Z'
        item=load()[0]
        state,a,h,p=run_agent(item,DeepSeekClient(),search)
        t=p['telemetry']
        print(state,p['error'],p['execution']['architecture'],len(t['llm_requests']),
              [e['tool'] for e in t['tools']],t['input_tokens'],t['output_tokens'],t['total_elapsed_ms'])
        out=ROOT/'evaluation'/('v12_'+a['run_id'])
        out.mkdir(parents=True,exist_ok=True)
        print(out)
        (out/'run.json').write_text(json.dumps(get(a['run_id']),ensure_ascii=False,indent=2),encoding='utf-8')
        if state!='ready_for_review': raise SystemExit(1)
        draft=p['report']['appeal_draft']
        try: appeal_package(item,a,draft,h)
        except ValueError as exc:
            if str(exc)!='REVIEW_REQUIRED': raise
        else: raise AssertionError('Unreviewed export')
        save_review(item,a,draft,h,'AUTOMATED_V12_TEST',[i['issue_id'] for i in a['issues'] if i['severity']=='major'])
        name,data=appeal_package(item,a,draft,h)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for entry in json.loads(z.read('evidence_manifest.json')):
                assert hashlib.sha256(z.read(entry['path'])).hexdigest()==entry['sha256']
        (out/name).write_bytes(data)
        print('unreviewed blocked, test review, hashes verified',get(a['run_id'])['status'])

if __name__=='__main__':
    try: main()
    finally: stop()
