import os,sys,runpy
from pathlib import Path
_dll_dir=Path(sys.prefix)/'Library/bin'
_handle=os.add_dll_directory(str(_dll_dir)) if os.name=='nt' and _dll_dir.is_dir() else None
sys.argv=['streamlit','run',str(Path(__file__).with_name('app.py')),'--server.address','127.0.0.1','--server.port',os.environ.get('DISPUTEPILOT_PORT','8501'),'--server.headless','true','--theme.base','light','--theme.primaryColor','#163b6c','--theme.backgroundColor','#ffffff','--theme.secondaryBackgroundColor','#f7f9fc','--theme.textColor','#24364b','--theme.font','sans serif']
runpy.run_module('streamlit',run_name='__main__')
