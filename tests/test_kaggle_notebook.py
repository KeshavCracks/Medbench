"""Offline checks of Kaggle notebook configuration; no real GPU or browser."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1]
def cells():return json.loads((ROOT/'MedWorkbench_Kaggle.ipynb').read_text())['cells']
def find(needle):return next(''.join(c['source']) for c in cells() if needle in ''.join(c['source']))
def test_kaggle_code_compiles_and_has_no_tunnel():
    for idx,c in enumerate(cells()):
        if c['cell_type']=='code':compile(''.join(c['source']),f'kaggle-cell-{idx}','exec')
    code='\n'.join(''.join(c['source']) for c in cells() if c['cell_type']=='code')
    assert 'cloudflared' not in code and 'USE_PUBLIC_WEB' not in code
    assert 'notebook_ui.show(client)' in code
    stop=find('STOP_SESSION = False')
    assert "'server_process'" in stop and "'model_process'" in stop
