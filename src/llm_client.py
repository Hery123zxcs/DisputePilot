"""DeepSeek Chat Completions adapter; credentials never enter logs."""
import os
import requests
import time
from datetime import datetime,timezone

def utc_stamp(): return datetime.now(timezone.utc).isoformat()

def setting(name):
    value=os.environ.get(name,'')
    if not value and os.name=='nt':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,'Environment') as key:
                value=winreg.QueryValueEx(key,name)[0]
        except OSError:
            pass
    return value.strip()

class LLMClient:
    def complete(self, messages, tools, timeout):
        raise NotImplementedError

def configuration_status():
    loaded=bool(setting('DEEPSEEK_API_KEY'))
    return dict(api_key_loaded=loaded,key_source=('进程环境变量' if os.environ.get('DEEPSEEK_API_KEY','').strip() else 'Windows 用户环境变量') if loaded else '未读取',model=setting('DEEPSEEK_MODEL') or None)

class DeepSeekClient(LLMClient):
    execution_kind='real_llm'
    def __init__(self):
        self.events=[]
        self.key = setting('DEEPSEEK_API_KEY')
        self.model = setting('DEEPSEEK_MODEL')
        if not self.key or not self.model:
            raise RuntimeError('DEEPSEEK_API_KEY and DEEPSEEK_MODEL must be configured locally')

    def complete(self, messages, tools, timeout=30):
        started=time.monotonic()
        event=dict(model=self.model,requested_model=self.model,response_model=None,usage=None,elapsed_ms=None,status='running',cost=None,started_at=utc_stamp(),error=None)
        self.events.append(event)
        try:
            response = requests.post('https://api.deepseek.com/chat/completions',
                headers={'Authorization':'Bearer '+self.key},
                json={'model':self.model,'messages':messages,'tools':tools,
                      'thinking':{'type':'disabled'}}, timeout=timeout)
            if response.status_code != 200:
                raise RuntimeError('MODEL_HTTP_'+str(response.status_code))
            payload=response.json()
            event.update(usage=payload.get('usage'),response_model=payload.get('model'),request_id=payload.get('id'))
            message = payload['choices'][0]['message']
            event['status']='ok'
            return {k:v for k,v in message.items() if k in ['role','content','tool_calls']}
        except requests.RequestException:
            event.update(status='failed',error='MODEL_CONNECTION_FAILED')
            raise RuntimeError('MODEL_CONNECTION_FAILED') from None
        except RuntimeError as exc:
            event.update(status='failed',error=str(exc))
            raise
        except (ValueError,KeyError,IndexError,TypeError):
            event.update(status='failed',error='MODEL_INVALID_RESPONSE')
            raise RuntimeError('MODEL_INVALID_RESPONSE') from None
        finally:
            event['elapsed_ms']=round((time.monotonic()-started)*1000)
            event['finished_at']=utc_stamp()
