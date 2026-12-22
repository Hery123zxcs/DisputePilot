"""Read-only tools. Scope comes exclusively from the selected case."""
import json
import time
from jsonschema import validate, ValidationError
from .core import ROOT
from .rag import IndexUnavailable

CONTRACTS = json.loads((ROOT / 'contracts/tools.json').read_text(encoding='utf-8'))
SCHEMAS = {t['function']['name']: t['function']['parameters'] for t in CONTRACTS}

def required_tools(item):
    required={'get_order','get_tracking','search_official_rules'}
    if item.get('messages'): required.add('get_customer_messages')
    return required

def evidence_status(item,results):
    states={name:'not_queried' for name in SCHEMAS}
    if not item['order'].get('store_policy_version'): states['get_store_policy']='not_applicable'
    for event in results:
        r=event['result']
        data=r.get('data') or {}
        states[event['tool']]=('empty' if not data.get('records',data) else 'available') if r['ok'] else ('missing' if r['error']['code']=='NOT_FOUND' else 'failed')
    return states

class Executor:
    def __init__(self, item, run_id, search=None):
        self.item, self.run_id, self.search = item, run_id, search
        self.trace = []
        self.calls = 0
        self.results = []
        self.retry_counts = {}

    def execute(self, name, args, call_id, retry=0):
        started = time.monotonic()
        result = dict(ok=False, data=None, evidence_ids=[], error=None,
                      tool_call_id=call_id, run_id=self.run_id)
        code = None
        if self.calls >= 12:
            code = 'BUDGET_EXHAUSTED'
        else:
            self.calls += 1
            self.retry_counts[call_id]=retry
            try:
                if name not in SCHEMAS:
                    code = 'FORBIDDEN'
                else:
                    validate(args, SCHEMAS[name])
                    c, o = self.item['case'], self.item['order']
                    if o['merchant_id'] != c['merchant_id'] or o['order_id'] != c['order_id']:
                        code = 'FORBIDDEN'
                    elif 'order_id' in args and args['order_id'] != c['order_id']:
                        code = 'FORBIDDEN'
                    elif name == 'get_tracking' and args['tracking_number'] != o['tracking_number']:
                        code = 'FORBIDDEN'
                    elif name == 'search_official_rules' and args['platform'] != c['payment_platform']:
                        code = 'FORBIDDEN'
                    elif name in self.item.get('faults', {}):
                        code = self.item['faults'][name]['code']
                    elif name == 'search_official_rules':
                        if self.search is None:
                            code = 'INDEX_UNAVAILABLE'
                        else:
                            result['data'] = {'records': self.search(**args)}
                    else:
                        key = {'get_order':'order', 'get_tracking':'tracking',
                               'get_customer_messages':'messages', 'get_store_policy':'store_policy'}[name]
                        data = self.item.get(key)
                        if key == 'store_policy' and data and data['version'] != o['store_policy_version']:
                            data = None
                        if data is None:
                            code = 'NOT_FOUND'
                        else:
                            result['data'] = {'records':data} if isinstance(data,list) else data
                            result['evidence_ids'] = [f"E-{c['case_id']}-{key.upper()}"]
            except ValidationError:
                code = 'INVALID_ARGS'
            except IndexUnavailable:
                code = 'INDEX_UNAVAILABLE'
            except Exception:
                code = 'UPSTREAM_ERROR'
        result['ok'] = code is None
        if code:
            result['error'] = dict(code=code,message=code,retryable=code in ['TIMEOUT','UPSTREAM_ERROR'])
        self.results.append(dict(tool=name,arguments=args,result=result))
        safe_args={k:v for k,v in args.items() if k in SCHEMAS.get(name,{}).get('properties',{})} if isinstance(args,dict) else None
        self.trace.append(dict(tool=name,tool_call_id=call_id,arguments=safe_args,retry=retry,ok=result['ok'],
                               error=code,elapsed_ms=round((time.monotonic()-started)*1000)))
        return result
