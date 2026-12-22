import json
from .core import db
from .clock import now

STATES={'pending','running','needs_evidence','ready_for_review','manual_review','reviewed','exported','failed','timed_out','out_of_scope'}

def save(task_id,case_id,state,mode=None,payload=None):
    if state not in STATES: raise ValueError('Unknown task state')
    with db() as c:
        c.execute('CREATE TABLE IF NOT EXISTS tasks (task_id TEXT PRIMARY KEY,case_id TEXT,mode TEXT,status TEXT,created_at TEXT,updated_at TEXT,payload TEXT)')
        row=c.execute('SELECT mode,payload FROM tasks WHERE task_id=?',(task_id,)).fetchone()
        mode=mode or (row[0] if row else 'workflow')
        if payload is None: payload=json.loads(row[1]) if row else {}
        if 'workflow' in payload and state not in ('pending','running'):
            payload['workflow']['final_status']=state
            if state in ('reviewed','ready_for_review','exported'):
                payload['workflow']['stage']='exported' if state=='exported' else 'human_review'
        content=json.dumps(payload,ensure_ascii=False)
        stamp=now().isoformat()
        c.execute('INSERT INTO tasks VALUES (?,?,?,?,?,?,?) ON CONFLICT(task_id) DO UPDATE SET status=excluded.status,updated_at=excluded.updated_at,payload=excluded.payload',
                  (task_id,case_id,mode,state,stamp,stamp,content))
        c.execute('UPDATE runs SET status=? WHERE id=?',(state,task_id))

def get(task_id):
    with db() as c:
        try: row=c.execute('SELECT task_id,case_id,mode,status,payload,created_at,updated_at FROM tasks WHERE task_id=?',(task_id,)).fetchone()
        except Exception: return None
    return dict(task_id=row[0],case_id=row[1],mode=row[2],status=row[3],payload=json.loads(row[4]),created_at=row[5],updated_at=row[6]) if row else None
