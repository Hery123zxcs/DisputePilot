import json,unittest
from unittest.mock import patch
from src.core import load
from src.agent import run_agent
from src.tasks import get,save
from src.tools import Executor
from src.workflow import save_edited_order
from src.exporter import save_review,appeal_package
from test_agent_v11 import DecisionFixture
from test_workflow import RULE

class Selective(DecisionFixture):
    def __init__(self,*skip,repeat=False,broken=False):
        super().__init__()
        self.skip,self.repeat,self.broken=skip,repeat,broken

    def complete(self,messages,tools,timeout):
        if self.round and (self.broken or 'supported values: ' not in messages[-1]['content']):
            self.round+=1
            return dict(role='assistant',content='{' if self.broken else '{"done":true}')
        response=super().complete(messages,tools,timeout)
        if self.round==1:
            calls=response['tool_calls']
            calls[:]=[c for c in calls if c['function']['name'] not in self.skip]
            if self.repeat: calls.append(dict(calls[0],id='repeat'))
        return response

class HybridTests(unittest.TestCase):
    def setUp(self): self.item=load()[0]
    def execute(self,client=None,rule=RULE):
        return run_agent(self.item,client or Selective(),lambda **kw:[rule])

    def blocked(self,status='manual_review'):
        client=Selective()
        state,a,h,p=self.execute(client)
        self.assertEqual((state,client.round,p['tool_results']),(status,0,[]))
        self.assertEqual(p['workflow']['stage'],'preflight')
        self.assertFalse(a['response_blocks'])

    def test_scope(self):
        self.item=load()[5]
        self.blocked('out_of_scope')
    def test_ownership(self):
        self.item['order']['merchant_id']='foreign'
        self.blocked()
    def test_deadline(self):
        self.item['case']['deadline_at']='bad'
        self.blocked()
    def test_refund(self):
        self.item['order']['refund_amount_minor']=1
        self.blocked()
    def test_missing_core(self):
        state,a,h,p=self.execute(Selective('get_tracking'))
        self.assertEqual(state,'needs_evidence')
        self.assertIn('get_tracking',p['workflow']['missing_evidence'])
        self.assertFalse(a['response_blocks'])
    def test_optional_policy(self):
        state,a,h,p=self.execute(Selective('get_store_policy'))
        self.assertEqual(state,'ready_for_review')
        self.assertEqual(len(p['tool_results']),4)
        self.assertIn('PURCHASE_POLICY_MISSING',p['report']['missing_evidence'])
        self.assertEqual(p['workflow']['tool_status']['get_store_policy'],'not_queried')
    def test_duplicate(self):
        state,a,h,p=self.execute(Selective(repeat=True))
        self.assertEqual(len(p['tool_results']),5)
        self.assertEqual(len(p['workflow']['completed_tools']),5)
    def test_empty(self):
        self.item['messages']=[]
        state,a,h,p=self.execute()
        self.assertEqual(p['workflow']['tool_status']['get_customer_messages'],'empty')
        self.assertIn('NO_MESSAGES_RETURNED',p['report']['missing_evidence'])
    def test_missing_messages(self):
        self.item['messages']=None
        client=Selective()
        state,a,h,p=self.execute(client)
        self.assertEqual(client.round,2)
        self.assertIn('MESSAGES_UNKNOWN',p['report']['missing_evidence'])
    def test_three_tools(self):
        self.item['messages']=[]
        self.item['order']['store_policy_version']=None
        state,a,h,p=self.execute(Selective('get_customer_messages','get_store_policy'))
        self.assertEqual(len(p['tool_results']),3)
        self.assertEqual(p['workflow']['tool_status']['get_store_policy'],'not_applicable')
    def test_transient(self):
        original=Executor.execute
        def once(ex,name,args,cid,retry=0):
            if name=='get_tracking' and not retry:
                ex.item['faults'][name]={'code':'TIMEOUT'}
                try: return original(ex,name,args,cid,retry)
                finally: del ex.item['faults'][name]
            return original(ex,name,args,cid,retry)
        with patch.object(Executor,'execute',once): state,a,h,p=self.execute()
        self.assertEqual(state,'ready_for_review')
        self.assertEqual([(t['retry'],t['ok']) for t in p['telemetry']['tools'] if t['tool']=='get_tracking'],[(0,False),(1,True)])
        self.assertEqual(p['workflow']['completed_tools'].count('get_tracking'),1)
    def test_budget(self):
        class Many:
            def complete(self,*args):
                calls=[dict(id=str(i),function=dict(name='search_official_rules',arguments=json.dumps(dict(query=str(i),platform='shopify_payments')))) for i in range(12)]
                return dict(role='assistant',tool_calls=calls)
        state,a,h,p=self.execute(Many())
        self.assertEqual(len(p['tool_results']),12)
        self.assertEqual(p['error'],'TOOL_BUDGET_EXHAUSTED')
        self.assertFalse(a['response_blocks'])
    def test_conflict(self):
        self.item=load()[4]
        state,a,h,p=self.execute()
        self.assertIn('MESSAGE_CONFLICT',p['workflow']['conflicting_evidence'])
        self.assertEqual(state,'manual_review')
        self.assertFalse(a['response_blocks'])
    def test_cannot_hide_adverse_messages(self):
        self.item=load()[4]
        state,a,h,p=self.execute(Selective('get_customer_messages'))
        self.assertEqual(state,'manual_review')
        self.assertIn('MESSAGE_CONFLICT',p['workflow']['conflicting_evidence'])
        self.assertFalse(a['response_blocks'])
    def test_empty_rule_results(self):
        state,a,h,p=run_agent(self.item,Selective(),lambda **kw:[])
        self.assertEqual(state,'needs_evidence')
        self.assertFalse(a['response_blocks'])
        self.assertEqual(p['workflow']['tool_status']['search_official_rules'],'empty')
    def test_tampered_attachment(self):
        self.item['evidence_manifest'][0]['sha256']='0'*64
        state,a,h,p=self.execute()
        self.assertNotEqual(state,'ready_for_review')
        self.assertFalse(a['response_blocks'])
    def test_invalid_json(self):
        state,a,h,p=self.execute(Selective(broken=True))
        self.assertEqual(p['error'],'INVALID_MODEL_JSON')
        self.assertFalse(a['response_blocks'])
    def test_changed_order(self):
        original=Executor.execute
        def wrong(ex,name,*args,**kw):
            response=original(ex,name,*args,**kw)
            if name=='get_order': response['data']=dict(response['data'],amount_minor=1)
            return response
        with patch.object(Executor,'execute',wrong): state,a,h,p=self.execute()
        self.assertEqual((state,p['error']),('manual_review','SOURCE_MISMATCH'))
        self.assertFalse(a['response_blocks'])
    def test_platform(self):
        state,a,h,p=self.execute(rule=dict(RULE,platform='stripe'))
        self.assertEqual(p['error'],'RULE_PLATFORM_MISMATCH')
        self.assertFalse(a['response_blocks'])
    def test_review_edit_export(self):
        state,a,h,p=self.execute()
        draft=p['report']['appeal_draft']
        ack=[i['issue_id'] for i in a['issues'] if i['severity']=='major']
        with patch('src.exporter.verified_policy_rules',return_value=h):
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'): appeal_package(self.item,a,draft,h)
            save_review(self.item,a,draft,h,'FAKE TEST',ack)
            edited='\n\n'.join(reversed(draft.split('\n\n')))
            new=save_edited_order(self.item,a,edited,h)
            with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'): appeal_package(self.item,new,edited,h)
            save_review(self.item,new,edited,h,'FAKE TEST',ack)
            self.assertTrue(appeal_package(self.item,new,edited,h)[1].startswith(b'PK'))
            self.assertEqual(get(a['run_id'])['payload']['workflow']['final_status'],'exported')
    def test_identity(self):
        state,a,h,p=self.execute()
        flow=p['workflow']
        self.assertEqual(flow['architecture'],'workflow_single_agent')
        self.assertEqual((flow['case_id'],flow['run_id']),(a['case_id'],a['run_id']))
        self.assertTrue(all(t['result']['run_id']==a['run_id'] for t in p['tool_results']))
        self.assertTrue(flow['human_review_required'])
    def test_failure_saved(self):
        self.item=load()[3]
        state,a,h,p=self.execute()
        stored=get(a['run_id'])['payload']
        self.assertEqual(stored['error'],'TIMEOUT')
        self.assertEqual(len(stored['tool_results']),6)
        self.assertEqual(stored['timeline'][-1]['status'],'failed')
    def test_legacy(self):
        save('legacy-test','DP1001','reviewed',payload={'old':True})
        self.execute()
        self.assertEqual(get('legacy-test')['payload'],{'old':True})
    def test_six_cases(self):
        for self.item,expected in zip(load(),['ready_for_review','needs_evidence','manual_review','failed','manual_review','out_of_scope']):
            with self.subTest(case=self.item['case']['case_id']):
                state,a,h,p=self.execute()
                self.assertEqual(state,expected)
                if state!='ready_for_review': self.assertFalse(a['response_blocks'])
                print(self.item['case']['case_id'],state,len(p['tool_results']),p['workflow']['stage'])
