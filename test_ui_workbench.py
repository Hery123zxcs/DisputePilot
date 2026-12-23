import copy,unittest,os
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from src.core import ROOT,load,latest
from src.workspace import workspace,database_path
from src.clock import now
from src.orchestrator import bounded_call
from test_workflow import RULE
from test_agent_v11 import DecisionFixture

class WorkbenchTests(unittest.TestCase):
    def app(self): return AppTest.from_file(str(ROOT/'app.py'),default_timeout=20).run()
    def find(self,items,label): return next(x for x in items if x.label==label)
    def page(self,app,name):
        if name in ('Agent 工作台','评测分析','规则知识库') and name not in self.find(app.radio,'主导航').options:
            self.page(app,'系统设置')
            app.toggle[0].set_value(True).run()
        self.find(app.radio,'主导航').set_value({'概览':'Dashboard','证据报告':'分析报告'}.get(name,name)).run()
        self.assertFalse(app.exception)
    def demo(self,app): self.find(app.selectbox,'工作区').set_value('Demo 演示').run()
    def run_case(self,app,agent=False):
        self.demo(app); self.page(app,'Agent 工作台')
        self.find(app.selectbox,'选择案件').set_value('DP1001').run()
        self.find(app.radio,'执行架构').set_value('Single Agent' if agent else '固定 Workflow').run()
        self.find(app.button,'启动分析任务').click().run(); self.assertFalse(app.exception)
        self.page(app,'证据报告')
    def test_seven_pages_default_no_json(self):
        app=self.app()
        self.assertEqual(self.find(app.radio,'主导航').options,['Dashboard','案件管理','证据中心','分析报告','申诉材料','系统设置'])
        for page in self.find(app.radio,'主导航').options:
            self.page(app,page); self.assertEqual(len(app.json),0)
    def test_workflow_edit_review_export(self):
        with patch('src.ui.search',return_value=[RULE]),patch('src.ui.warmup',return_value=0),patch('src.exporter.verified_policy_rules',return_value=[RULE]):
            app=self.app(); self.run_case(app)
            body=app.text_area[0].value
            app.text_area[0].set_value('\n\n'.join(reversed(body.split('\n\n')))).run()
            self.find(app.button,'校验并保存编辑').click().run(); self.assertFalse(app.exception)
            self.find(app.text_input,'审核人标签').set_value('AUTOMATED_UI_REVIEW')
            for c in app.checkbox: c.check()
            app.run(); self.find(app.button,'保存审核').click().run()
            self.assertTrue(any('审核已保存' in s.value for s in app.success))
            self.find(app.button,'校验并生成材料包').click().run(); self.assertFalse(app.exception)
            self.assertEqual(len(app.get('download_button')),2)
            self.find(app.selectbox,'选择案件').set_value('DP1002').run(); self.assertFalse(app.text_area)
    def test_agent_timeline_and_metrics(self):
        with patch('src.ui.DeepSeekClient',DecisionFixture),patch('src.llm_client.setting',return_value='TEST'),patch('src.ui.search',return_value=[RULE]),patch('src.ui.warmup',return_value=0):
            app=self.app(); self.run_case(app,True)
            self.assertTrue(app.text_area)
            self.page(app,'Agent 工作台'); self.assertTrue(app.dataframe)
            ledgers=[d for d in app.dataframe if '顺序' in d.value.columns]
            self.assertEqual(len(ledgers),1)
            self.assertTrue(any('下载完整任务执行记录 JSON' in d.label for d in app.get('download_button')))
            self.page(app,'评测分析'); self.assertTrue(app.dataframe)
            self.assertTrue(any(m.label=='已记录工具调用' and int(m.value)>=5 for m in app.metric))
    def test_expired_start_disabled(self):
        from datetime import datetime,timezone
        with patch('src.ui.now',return_value=datetime(2030,1,1,tzinfo=timezone.utc)):
            app=self.app(); self.page(app,'Agent 工作台')
            self.assertTrue(self.find(app.button,'启动分析任务').disabled); self.assertTrue(app.warning)
    def test_debug_is_opt_in(self):
        app=self.app(); self.page(app,'系统设置'); app.toggle[0].set_value(True).run()
        self.page(app,'案件管理'); self.assertEqual(len(app.json),1)
        app.run(); self.assertEqual(len(app.json),1)
        self.page(app,'系统设置'); app.toggle[0].set_value(False).run()
        self.page(app,'案件管理'); self.assertEqual(len(app.json),0)
    def test_search_empty_state(self):
        app=self.app(); self.page(app,'案件管理'); self.find(app.text_input,'搜索案件').set_value('missing-case-999').run()
        self.assertTrue(any('没有符合' in x.value for x in app.info))
    def test_mobile_navigation_sync(self):
        app=self.app(); self.find(app.selectbox,'页面').set_value('系统设置').run()
        self.assertEqual(self.find(app.radio,'主导航').value,'系统设置')
        self.assertFalse(app.exception)
    def test_knowledge_search(self):
        with patch('src.ui.search',return_value=[dict(RULE,text='Official rule test body')]):
            app=self.app(); self.page(app,'规则知识库'); self.find(app.text_input,'检索官方规则').set_value('delivery').run()
            self.find(app.button,'检索规则').click().run(); self.assertFalse(app.exception)
            self.assertTrue(any('Official rule test body' in x.value for x in app.text))
    def test_demo_context_isolated_and_propagated(self):
        business=database_path(ROOT); before=load()
        with workspace(True):
            self.assertNotEqual(database_path(ROOT),business)
            self.assertEqual(now().isoformat(),'2026-12-01T08:00:00+00:00')
            self.assertEqual(bounded_call(lambda:database_path(ROOT),1),database_path(ROOT))
            data=load(); data[0]['order']['amount_minor']=1
        self.assertEqual(database_path(ROOT),business); self.assertEqual(load(),before)
    def test_live_observer_matches_actual_tool_trace(self):
        from src.agent import run_agent
        events=[]
        with workspace(True):
            state,a,h,p=run_agent(load()[0],DecisionFixture(),lambda **kw:[RULE],on_event=events.append)
        self.assertEqual(state,'ready_for_review')
        ends=[e for e in events if e['kind']=='tool_end']
        self.assertEqual(len(ends),5)
        self.assertEqual([e['tool_call_id'] for e in ends],[t['tool_call_id'] for t in p['telemetry']['tools']])
        self.assertEqual(events[0]['kind'],'decision')
        self.assertEqual(events[-1]['kind'],'validation')

if __name__=='__main__': unittest.main()
