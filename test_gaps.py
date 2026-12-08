import unittest,copy
from src.core import load
from src.workflow import preview
from test_workflow import RULE
class GapTests(unittest.TestCase):
 def test_policy_missing(self):
  i=load()[0]; i['order']['store_policy_version']='missing'; s,a,_=preview(i,lambda *args:[RULE]); self.assertEqual(s,'ready_for_review'); self.assertTrue(any(x['code']=='PURCHASE_POLICY_MISSING' and x['severity']=='major' for x in a['issues']))
 def test_empty_messages(self):
  i=load()[0]; i['messages']=[]; s,a,_=preview(i,lambda *args:[RULE]); self.assertEqual(s,'ready_for_review'); self.assertTrue(any(x['code']=='NO_MESSAGES_RETURNED' for x in a['issues']))
 def test_denial_not_confirmation(self):
  i=load()[0]; i['messages'][0]['body']='I have not received it'; s,a,_=preview(i,lambda *args:[RULE]); self.assertEqual(s,'ready_for_review'); self.assertTrue(any(x['code']=='DELIVERY_DENIAL' and x['severity']=='major' for x in a['issues'])); self.assertIn('not received',a['facts'][-1]['claim'])
if __name__=='__main__': unittest.main()
