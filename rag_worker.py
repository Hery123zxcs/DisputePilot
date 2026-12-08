import json,sys
from src.rag import search
if __name__=='__main__':
 if '--serve' in sys.argv:
  try:
   search('physical delivery evidence','shopify_payments')
   print(json.dumps({'ready':True}),flush=True)
  except Exception:
   print(json.dumps({'ready':False}),flush=True); sys.exit(1)
  for line in sys.stdin:
   try: result={'ok':True,'data':search(**json.loads(line))}
   except Exception: result={'ok':False,'data':None}
   print(json.dumps(result,ensure_ascii=True),flush=True)
 else:
  try: print(json.dumps(search(**json.load(sys.stdin)),ensure_ascii=True))
  except Exception: sys.exit(1)
