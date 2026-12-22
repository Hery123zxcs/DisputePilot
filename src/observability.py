"""Recorded public protocol only. No invented reasoning or secret configuration."""
import copy,json,time
from datetime import datetime,timezone

def stamp(): return datetime.now(timezone.utc).isoformat()

def source_of(task):
    payload=task.get('payload',{})
    kind=payload.get('execution',{}).get('kind')
    if kind=='preflight_only': return 'Workflow 预检阻断 · 未调用模型'
    if kind: return {'real_llm':'真实模型 API','mock':'Mock 测试','workflow':'固定 Workflow','unknown':'未标识客户端'}.get(kind,'未标识客户端')
    if task.get('mode')=='workflow': return '固定 Workflow'
    models=[e.get('model') for e in payload.get('telemetry',{}).get('llm_requests',[])]
    if any(m=='TEST_FIXTURE' for m in models): return 'Mock 测试（历史记录）'
    return '历史模型记录 · 调用来源未标记'

def cached_tokens(usage):
    if not isinstance(usage,dict): return None
    value=usage.get('prompt_cache_hit_tokens')
    return value if value is not None else (usage.get('prompt_tokens_details') or {}).get('cached_tokens')

def accumulated(events,key):
    values=[cached_tokens(e.get('usage')) if key=='cache' else (e.get('usage') or {}).get(key) for e in events]
    return sum(values) if values and all(isinstance(v,int) and not isinstance(v,bool) for v in values) else None

class Recorder:
    def __init__(self): self.events=[]; self.start=time.monotonic()
    def add(self,event):
        entry=copy.deepcopy(event)
        entry.update(sequence=len(self.events)+1,at=stamp(),offset_ms=round((time.monotonic()-self.start)*1000))
        self.events.append(entry)
        return entry

def historical_timeline(payload):
    """Protocol order is known; old absolute timestamps/round linkage are unknown."""
    if 'timeline' in payload: return payload['timeline']
    result=[]; metrics=iter(payload.get('telemetry',{}).get('llm_requests',[])); round_no=0; calls={}
    for message in payload.get('protocol_trace',[]):
        role=message.get('role')
        if role=='assistant':
            round_no+=1
            for call in message.get('tool_calls') or []:
                fn=call['function']
                try: args=json.loads(fn['arguments'])
                except (ValueError,TypeError): args=fn.get('arguments')
                calls[call['id']]=dict(tool=fn['name'],arguments=args)
            result.append(dict(kind='llm_end',round=round_no,response=message,metrics=next(metrics,{}),at=None,status='recorded',next_action=None))
        elif role=='tool':
            try: value=json.loads(message.get('content',''))
            except (ValueError,TypeError): value={'recorded_content':message.get('content')}
            result.append(dict(kind='tool_end',round=round_no,tool_call_id=message.get('tool_call_id'),result=value,at=None,**calls.get(message.get('tool_call_id'),{})))
    if not result:
        for tool in payload.get('telemetry',{}).get('tools',[]): result.append(dict(tool,kind='tool_end',at=None))
        for metrics in payload.get('telemetry',{}).get('llm_requests',[]): result.append(dict(kind='llm_end',metrics=metrics,at=None))
    return result

def export_record(task):
    return json.dumps({'record_schema':'disputepilot.execution.v1','task':task,'notes':'Only recorded API responses, tool results and controller actions. Missing historical fields remain unknown. No private model reasoning.'},ensure_ascii=False,indent=2).encode('utf-8')
