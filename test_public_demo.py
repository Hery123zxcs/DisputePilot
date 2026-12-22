import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

from public_demo.snapshot import search
from src.core import ROOT, load
from src.workspace import workspace
from src.workflow import preview


class PublicDemo(unittest.TestCase):
    def test_snapshot_scope(self):
        q = 'physical product not received delivery evidence'
        self.assertFalse(search(q, 'stripe'))
        self.assertFalse(search('refund', 'shopify_payments'))
        with patch('public_demo.snapshot.BODY', 'invalid'), workspace(True):
            state, a, hits = preview(load()[0], search, persist=False)
            self.assertFalse(hits or a['response_blocks'])
            self.assertEqual(state, 'needs_evidence')

    def test_live_and_replay(self):
        with patch('src.core.db', side_effect=AssertionError), patch('requests.post', side_effect=AssertionError) as post:
            app = AppTest.from_file(str(ROOT / 'public_demo/app.py'), default_timeout=15).run()
            for i, expected in enumerate(['待人工审核', '等待补证', '转人工复核', '安全终止', '转人工复核', '范围外']):
                app.selectbox[0].select(f'DP100{i+1}').run()
                app.button[0].click().run()
                self.assertFalse(app.exception)
                self.assertEqual(app.metric[0].value, expected)
            other = AppTest.from_file(str(ROOT / 'public_demo/app.py')).run()
            self.assertFalse(other.metric)
            app.radio[0].set_value('历史 Agent 回放').run()
            for i, count in enumerate([5, 5, 5, 6, 5, 0]):
                app.selectbox[0].select(f'DP100{i+1}').run()
                self.assertFalse(app.exception)
                self.assertEqual(int(app.metric[2].value), count)
            app.radio[0].set_value('实验结果').run()
            self.assertFalse(app.exception)
            app.radio[0].set_value('架构图').run()
            for name in ['产品架构', '技术架构', '业务流程']:
                next(r for r in app.radio if r.label == '视图').set_value(name).run()
                self.assertFalse(app.exception)
            post.assert_not_called()
