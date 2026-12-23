import unittest
from unittest.mock import Mock
from src.routing import route,execute
from src.core import load
from src.workspace import workspace
from src.tasks import get
from test_workflow import RULE

class Routing(unittest.TestCase):
    def test_paths(self):
        with workspace(True):
            self.assertEqual([route(x)[0] for x in load()],['workflow','workflow','agent','workflow','agent','stop'])
    def test_safe(self):
        with workspace(True):
            for i in (0,1,3,5):
                model=Mock()
                state,a,_,p=execute(load()[i],lambda *args:[RULE],model)
                model.assert_not_called()
                self.assertTrue(get(a['run_id'])['payload']['routing']['reason'])
            self.assertEqual(execute(load()[2],None)[0],'manual_review')
            x=load()[0]
            x['order']['merchant_id']='wrong'
            self.assertEqual(route(x)[0],'stop')


    def test_conflict_real_dispatch_with_fake_model(self):
        from test_agent_v11 import DecisionFixture
        with workspace(True):
            state,a,h,p=execute(load()[2],lambda **kw:[RULE],DecisionFixture)
            self.assertEqual(p['routing']['selected'],'agent')
            self.assertGreater(len(p['telemetry']['tools']),0)
            self.assertEqual(state,'manual_review')
            self.assertFalse(a['response_blocks'])
