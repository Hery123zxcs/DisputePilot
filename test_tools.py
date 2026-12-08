import unittest
from src.core import load
from src.tools import Executor

class ToolTests(unittest.TestCase):
    def setUp(self): self.e = Executor(load()[0], 'test-run')
    def test_foreign_order(self):
        self.assertEqual(self.e.execute('get_order',{'order_id':'ORDER1002'},'1')['error']['code'],'FORBIDDEN')
    def test_scope_injection(self):
        self.assertEqual(self.e.execute('get_order',{'order_id':'ORDER1001','merchant_id':'OTHER'},'1')['error']['code'],'INVALID_ARGS')
    def test_unknown_tool(self):
        self.assertEqual(self.e.execute('refund',{},'1')['error']['code'],'FORBIDDEN')
    def test_budget(self):
        for i in range(12): self.assertTrue(self.e.execute('get_order',{'order_id':'ORDER1001'},str(i))['ok'])
        self.assertEqual(self.e.execute('get_order',{'order_id':'ORDER1001'},'13')['error']['code'],'BUDGET_EXHAUSTED')
    def test_call_binding(self):
        r=self.e.execute('get_order',{'order_id':'ORDER1001'},'abc')
        self.assertEqual((r['tool_call_id'],r['run_id']),('abc','test-run'))
    def test_cross_platform(self):
        r=self.e.execute('search_official_rules',{'query':'delivery','platform':'stripe'},'1')
        self.assertEqual(r['error']['code'],'FORBIDDEN')

if __name__ == '__main__': unittest.main()
