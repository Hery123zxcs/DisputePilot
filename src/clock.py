import os
from datetime import datetime, timezone

def now():
    from .workspace import demo_mode,DEMO_TIME
    if demo_mode.get(): return datetime.fromisoformat(DEMO_TIME)
    fixed=os.environ.get('DISPUTEPILOT_TEST_TIME')
    if fixed:
        if not os.environ.get('DISPUTEPILOT_TEST_DB'):
            raise RuntimeError('Fixed clock requires isolated test database')
        result=datetime.fromisoformat(fixed.replace('Z','+00:00'))
        if result.tzinfo is None: raise ValueError('Timezone required')
        return result
    return datetime.now(timezone.utc)
