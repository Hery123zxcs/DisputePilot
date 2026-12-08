import copy,io,json,unittest,uuid,zipfile
from src.core import load,analyze
from src.analysis import validate_analysis
from src.exporter import save_review,require_current_review,diagnostic_package
class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.item=load()[0]; _,self.a=analyze(self.item)
        self.a.update(run_id=uuid.uuid4().hex,disposition='eligible_for_draft',issues=[])
        support=dict(evidence_id='E-DP1001-ORDER',locator='/order_id',quote=None,quote_start=None,quote_end=None)
        claim='/order_id = "ORDER1001"'
        self.a['facts']=[dict(fact_id='F1',kind='structured_fact',claim=claim,supports=[support])]
        self.a['response_blocks']=[dict(text_en=claim,fact_ids=['F1'])]
    def test_valid_exact_fact(self): self.assertTrue(validate_analysis(self.a,self.item,self.a['run_id'],[]))
    def test_invented_fact_with_valid_id(self):
        self.a['facts'][0]['claim']='Delivered on 2026-11-01'
        with self.assertRaisesRegex(ValueError,'UNSUPPORTED_FACT'): validate_analysis(self.a,self.item,self.a['run_id'],[])
    def test_edit_invalidates_review(self):
        from src.workflow import preview
        from test_workflow import RULE
        _,analysis,hits=preview(self.item,lambda *args:[RULE])
        draft='\n\n'.join(b['text_en'] for b in analysis['response_blocks'])
        save_review(self.item,analysis,draft,hits,'test reviewer',[i['issue_id'] for i in analysis['issues'] if i['severity']=='major'])
        require_current_review(self.item,analysis,draft,hits)
        with self.assertRaisesRegex(ValueError,'REVIEW_INVALIDATED'): require_current_review(self.item,analysis,draft+'edited',hits)
    def test_unapproved(self):
        with self.assertRaisesRegex(ValueError,'REVIEW_REQUIRED'): require_current_review(self.item,self.a,'first',[])
    def test_diagnostic_no_body(self):
        with zipfile.ZipFile(io.BytesIO(diagnostic_package(self.item,self.a))) as z:
            self.assertNotIn('response.md',z.namelist())
            self.assertEqual(json.loads(z.read('case_analysis.json'))['response_blocks'],[])
            self.assertIn('data/evidence/DP1001/tracking.txt',z.namelist())
if __name__=='__main__': unittest.main()
