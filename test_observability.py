import json,unittest,copy
from unittest.mock import patch,Mock
from src.agent import run_agent
from src.core import load
from src.tasks import get
from src.llm_client import DeepSeekClient,configuration_status
from src.observability import source_of,historical_timeline,export_record,cached_tokens,accumulated
from test_agent_v11 import DecisionFixture
from test_workflow import RULE

class ObservabilityTests(unittest.TestCase):
    def client(self):
        with patch('src.llm_client.setting',side_effect=lambda k:'SECRET_SENTINEL_DO_NOT_EXPORT' if k.endswith('KEY') else 'deepseek-flash'): return DeepSeekClient()
    def test_api_failure_persisted_no_fallback(self):
        client=self.client()
        with patch('src.llm_client.requests.post',return_value=Mock(status_code=401)) as call:
            state,a,h,p=run_agent(load()[0],client,lambda **kw:[RULE])
        self.assertEqual(call.call_count,1); self.assertEqual(state,'failed'); self.assertEqual(p['error'],'MODEL_HTTP_401')
        self.assertEqual(p['execution']['kind'],'real_llm'); self.assertEqual(p['tool_results'],[])
        failures=[e for e in p['timeline'] if e['kind']=='llm_end']
        self.assertEqual(failures[0]['error'],'MODEL_HTTP_401'); self.assertIsNone(p['telemetry']['input_tokens'])
        serialized=export_record(get(a['run_id'])).decode()
        self.assertNotIn('SECRET_SENTINEL_DO_NOT_EXPORT',serialized); self.assertNotIn('Authorization',serialized)
    def test_llm_usage_response_model_and_timestamps(self):
        client=self.client(); usage={'prompt_tokens':20,'completion_tokens':4,'prompt_cache_hit_tokens':12}
        response=Mock(status_code=200); response.json.return_value=dict(model='server-actual-model',id='provider-id',usage=usage,choices=[{'message':{'role':'assistant','content':'{}','reasoning_content':'PRIVATE_NOT_RECORDED'}}])
        with patch('src.llm_client.requests.post',return_value=response): result=client.complete([],[],30)
        event=client.events[0]
        self.assertEqual(event['response_model'],'server-actual-model'); self.assertEqual(event['usage'],usage)
        self.assertTrue(event['started_at']<=event['finished_at']); self.assertNotIn('reasoning_content',result)
        self.assertNotIn('PRIVATE_NOT_RECORDED',json.dumps(event))
    def test_mock_provenance_and_export_exact_record(self):
        seen=[]
        def observer(e):
            if e['kind']=='tool_end': seen.append(e['result'])
        state,a,h,p=run_agent(load()[0],DecisionFixture(),lambda **kw:[RULE],on_event=observer)
        task=get(a['run_id']); self.assertEqual(source_of(task),'Mock 测试')
        self.assertEqual(len(seen),5); self.assertEqual([e['sequence'] for e in p['timeline']],list(range(1,len(p['timeline'])+1)))
        self.assertEqual(p['timeline'][-1]['kind'],'task_end'); self.assertEqual(json.loads(export_record(task))['task'],task)
    def test_historical_protocol_only_no_invented_time(self):
        p={'protocol_trace':[{'role':'assistant','tool_calls':[dict(id='1',function=dict(name='get_order',arguments='{"order_id":"ORDER1001"}'))]},{'role':'tool','tool_call_id':'1','content':'{"ok":true,"data":{"order_id":"ORDER1001"}}'}]}
        entries=historical_timeline(p)
        self.assertTrue(all(e['at'] is None for e in entries)); self.assertEqual(entries[1]['tool'],'get_order')
        self.assertEqual(entries[1]['arguments'],{'order_id':'ORDER1001'})
        self.assertIn('来源未标记',source_of({'mode':'single_agent','payload':p}))
    def test_cache_missing_stays_unknown(self):
        self.assertEqual(cached_tokens({'prompt_tokens_details':{'cached_tokens':0}}),0)
        self.assertIsNone(accumulated([{'usage':{'prompt_tokens':5}},{'usage':None}],'prompt_tokens'))
    def test_configuration_status_contains_no_key(self):
        with patch('src.llm_client.setting',side_effect=lambda k:'HIDDEN_KEY' if k.endswith('KEY') else 'deepseek-flash'):
            status=configuration_status()
        self.assertTrue(status['api_key_loaded']); self.assertNotIn('HIDDEN_KEY',json.dumps(status)); self.assertEqual(status['model'],'deepseek-flash')
    def test_invalid_api_response_is_error(self):
        response=Mock(status_code=200); response.json.return_value={}
        client=self.client()
        with patch('src.llm_client.requests.post',return_value=response):
            with self.assertRaisesRegex(RuntimeError,'MODEL_INVALID_RESPONSE'): client.complete([],[],30)
        self.assertEqual(client.events[0]['status'],'failed')

if __name__=='__main__': unittest.main()
