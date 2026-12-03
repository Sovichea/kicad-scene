import runpy
from pathlib import Path
runpy.run_path(str(Path(__file__).resolve().parents[2] / 'demo/buck-converter/check.py'), run_name='__main__')
