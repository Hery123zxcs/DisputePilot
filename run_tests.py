"""All tests run in a temporary DB with an explicitly fixed clock."""
import os,tempfile,unittest,json
from pathlib import Path

if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='disputepilot-tests-') as directory:
        os.environ['DISPUTEPILOT_TEST_DB']=str(Path(directory)/'tests.sqlite3')
        os.environ['DISPUTEPILOT_TEST_TIME']=os.environ.get('DISPUTEPILOT_TEST_TIME','2026-12-01T08:00:00Z')
        suite=unittest.defaultTestLoader.discover(str(Path(__file__).parent),'test_*.py')
        result=unittest.TextTestRunner(verbosity=2).run(suite)
        report=dict(tests_run=result.testsRun,failures=[str(name) for name,_ in result.failures],errors=[str(name) for name,_ in result.errors],
                    clock=os.environ['DISPUTEPILOT_TEST_TIME'],database='temporary isolated database',llm='protocol fixtures unless separately reported',cost=None)
        (Path(__file__).parent/'evaluation/v11_unit_results.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        raise SystemExit(not result.wasSuccessful())
