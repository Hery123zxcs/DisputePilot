"""Persist real collection attempts separately from deterministic diagnostics."""
import datetime,json
from .core import db

def save_collection(case_id,run_id,model,result):
    # Store tool audit summaries, never headers, keys or hidden reasoning.
    payload={k:result[k] for k in ['status','error','trace','candidate'] if k in result}
    payload['protocol_trace']=[{k:v for k,v in message.items() if k in ['role','content','tool_calls','tool_call_id']}
                               for message in result.get('messages',[]) if message.get('role') in ['assistant','tool']]
    with db() as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS collections (run_id TEXT PRIMARY KEY, case_id TEXT, model TEXT, completed_at TEXT, payload TEXT)')
        conn.execute('INSERT INTO collections VALUES (?,?,?,?,?)',
                     (run_id,case_id,model,datetime.datetime.now(datetime.timezone.utc).isoformat(),json.dumps(payload,ensure_ascii=False)))

def latest_collection(case_id):
    with db() as conn:
        conn.execute('CREATE TABLE IF NOT EXISTS collections (run_id TEXT PRIMARY KEY, case_id TEXT, model TEXT, completed_at TEXT, payload TEXT)')
        row=conn.execute('SELECT payload FROM collections WHERE case_id=? ORDER BY rowid DESC LIMIT 1',(case_id,)).fetchone()
    return json.loads(row[0]) if row else None
