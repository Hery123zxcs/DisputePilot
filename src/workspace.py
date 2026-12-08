"""Per-session demo isolation; never change process-wide business clock or DB."""
from contextvars import ContextVar
from contextlib import contextmanager
from pathlib import Path
import json,os

demo_mode=ContextVar('disputepilot_demo',default=False)
DEMO_TIME='2026-12-01T08:00:00+00:00'

@contextmanager
def workspace(demo=False):
    token=demo_mode.set(demo)
    try: yield
    finally: demo_mode.reset(token)

def database_path(root):
    if demo_mode.get():
        override=os.environ.get('DISPUTEPILOT_TEST_DB')
        return str(Path(override).with_name(Path(override).stem+'-demo.sqlite3')) if override else str(root/'data/demo/app.sqlite3')
    return os.environ.get('DISPUTEPILOT_TEST_DB',str(root/'data/app.sqlite3'))

def cases(root):
    path=root/('data/demo/cases.json' if demo_mode.get() else 'data/cases.json')
    return json.loads(path.read_text(encoding='utf-8'))['cases']
