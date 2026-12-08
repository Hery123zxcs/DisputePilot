import json,unittest
from src.core import load
from src.tools import Executor
from src.orchestrator import collect
from src.evidence import verified_files
class Fake:
    def __init__(self): self.n=0
    def complete(self,messages,tools,timeout):
        self.n+=1
        if self.n==1:
            args=[{'order_id':'ORDER1001'},{'tracking_number':'SIMTRACK1001'},{'order_id':'ORDER1001'},{'order_id':'ORDER1001'},{'query':'delivery evidence','platform':'shopify_payments'}]
            return {'role':'assistant','content':None,'tool_calls':[{'id':str(i),'type':'function','function':{'name':t['function']['name'],'arguments':json.dumps(a)}} for i,(t,a) in enumerate(zip(tools,args))]}
        assert [m['tool_call_id'] for m in messages if m['role']=='tool']==['0','1','2','3','4']
        return {'role':'assistant','content':'{}'}
class LoopTests(unittest.TestCase):
    def test_multiple_calls(self):
        r=collect(Fake(),Executor(load()[0],'test',search=lambda **kw:[]))
        self.assertEqual(r['status'],'collected_unvalidated')
        self.assertEqual(len(r['trace']),5)
    def test_out_of_scope(self):
        client=Fake(); r=collect(client,Executor(load()[5],'test'))
        self.assertEqual(client.n,0); self.assertEqual(r['status'],'out_of_scope')
    def test_attachments(self):
        self.assertEqual(sum(len(verified_files(x)) for x in load()),23)
if __name__=='__main__': unittest.main()
