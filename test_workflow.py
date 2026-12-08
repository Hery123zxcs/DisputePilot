import unittest
from unittest.mock import patch
from src.core import load
from src.workflow import preview
from src.exporter import save_review,require_current_review
RULE=dict(source_id='TEST',chunk_id='TEST-CHUNK',platform='shopify_payments',section='TEST ONLY',url='https://help.shopify.com/test',retrieved_at='2026-12-01T08:00:00Z',snapshot_sha256='0'*64)
class WorkflowTests(unittest.TestCase):
    def test_six_cases_with_stub_search(self):
        # This is a local integration test, never a real RAG acceptance result.
        expected=['ready_for_review','needs_evidence','manual_review','failed','manual_review','out_of_scope']
        for item,want in zip(load(),expected):
            state,a,hits=preview(item,lambda *args:[RULE])
            self.assertEqual(state,want)
            if state!='ready_for_review': self.assertEqual(a['response_blocks'],[])
    def test_review_edit_invalidation_in_workflow(self):
        item=load()[0]; state,a,hits=preview(item,lambda *args:[RULE])
        body='\n\n'.join(b['text_en'] for b in a['response_blocks'])
        ack=[i['issue_id'] for i in a['issues'] if i['severity']=='major']
        save_review(item,a,body,hits,'integration-test',ack)
        require_current_review(item,a,body,hits)
        with self.assertRaisesRegex(ValueError,'REVIEW_INVALIDATED'):
            require_current_review(item,a,body+'changed',hits)
if __name__=='__main__': unittest.main()
