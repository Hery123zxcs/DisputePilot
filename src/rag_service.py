"""Isolated persistent RAG worker: cold start is separate from 10-second queries."""
import atexit,json,os,queue,subprocess,threading,time,sys
from .core import ROOT
_process=None
_lines=None
_lock=threading.RLock()
def stop():
 global _process
 if _process is not None:
  _process.kill(); _process.wait(timeout=5); _process=None
atexit.register(stop)
def warmup():
 global _process,_lines
 with _lock:
  if _process is not None and _process.poll() is None: return 0
  env=dict(os.environ,DISPUTEPILOT_RAG_WORKER='1'); env.pop('DEEPSEEK_API_KEY',None)
  if os.environ.get('DISPUTEPILOT_RAG_PYTHONPATH'): env['PYTHONPATH']=os.environ['DISPUTEPILOT_RAG_PYTHONPATH']
  start=time.monotonic()
  _process=subprocess.Popen([os.environ.get('DISPUTEPILOT_RAG_PYTHON',sys.executable),str(ROOT/'rag_worker.py'),'--serve'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8',env=env,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
  _lines=queue.Queue(); process=_process; lines=_lines
  def reader():
   for line in process.stdout: lines.put(line)
   lines.put('')
  threading.Thread(target=reader,daemon=True).start()
  try:
   if json.loads(lines.get(timeout=60)).get('ready') is not True: raise ValueError()
  except Exception:
   stop(); raise RuntimeError('INDEX_WARMUP_FAILED') from None
  return time.monotonic()-start
def query(query,platform):
 with _lock:
  warmup()
  try:
   _process.stdin.write(json.dumps(dict(query=query,platform=platform))+'\n'); _process.stdin.flush()
   response=json.loads(_lines.get(timeout=10))
   if not response['ok']: raise ValueError()
   return response['data']
  except Exception:
   stop(); raise RuntimeError('INDEX_UNAVAILABLE') from None
