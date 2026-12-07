"""Offline tests of notebook form logic using mocked Colab and API responses."""
import json,sys,types
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]

def notebook_cell(index):
    return ''.join(json.loads((ROOT/'MedWorkbench_Colab.ipynb').read_text())['cells'][index]['source'])

def test_colab_code_cells_compile_and_default_to_notebook():
    nb=json.loads((ROOT/'MedWorkbench_Colab.ipynb').read_text())
    for i,c in enumerate(nb['cells']):
        if c['cell_type']=='code' and i!=1:compile(''.join(c['source']),f'cell-{i}','exec')
    assert "PROFILE = 'gguf-26b-q3'" in notebook_cell(3)
    assert 'RUN_NOTEBOOK_TASK = True' in notebook_cell(7)
    assert 'SEARCH_PUBMED = False' in notebook_cell(7)
    assert 'ENABLE_PUBLIC_TUNNEL = False' in notebook_cell(9)
    assert 'token=False' in notebook_cell(4)

def test_notebook_task_with_attachment_and_opt_in_search(monkeypatch,capsys):
    import requests,getpass
    captured={'task':None,'uploaded':None}
    class Response:
        def __init__(self,payload):self.payload=payload
        def raise_for_status(self):pass
        def json(self):return self.payload
    class Session:
        trust_env=True
        def post(self,url,**kwargs):
            if url.endswith('/api/login'):return Response({'ok':True})
            if url.endswith('/api/upload'):
                captured['uploaded']=kwargs['files']['file'][0]
                return Response({'id':'file1','name':'fictional.txt','notice':''})
            if url.endswith('/api/tasks'):
                captured['task']=kwargs['json'];return Response({'id':'task1'})
            raise AssertionError(url)
        def get(self,url,**kwargs):
            if url.endswith('/api/status'):return Response({'status':'ready','profile':'gguf-26b-q3','context_tokens':2048})
            if url.endswith('/api/tasks/task1'):return Response({'status':'done','events':[{'text':'Read document'}],'answer':'42 fictional adults','sources':[{'title':'Public paper','url':'https://pubmed.ncbi.nlm.nih.gov/123/'}],'document_excerpts':[{'name':'fictional.txt','text':'42 adults','offset':0}],'evidence_status':{'documents_read':1}})
            raise AssertionError(url)
    monkeypatch.setattr(requests,'Session',Session);monkeypatch.setattr(getpass,'getpass',lambda prompt:'fake password')
    fake_colab=types.ModuleType('google.colab');fake_colab.files=types.SimpleNamespace(upload=lambda:{'fictional.txt':b'42 adults'})
    monkeypatch.setitem(sys.modules,'google.colab',fake_colab)
    code=notebook_cell(7).replace('UPLOAD_ATTACHMENTS = False','UPLOAD_ATTACHMENTS = True').replace('SEARCH_PUBMED = False','SEARCH_PUBMED = True').replace("PUBLIC_PUBMED_QUERY = ''","PUBLIC_PUBMED_QUERY = 'public query'")
    namespace={};exec(compile(code,'notebook-task','exec'),namespace)
    assert captured['uploaded']=='fictional.txt' and captured['task']['file_ids']==['file1']
    assert captured['task']['research'] and captured['task']['search_query']=='public query'
    output=capsys.readouterr().out
    assert '42 fictional adults' in output and 'DOCUMENT EXCERPT' in output and 'fake password' not in output
    assert len(namespace['NOTEBOOK_HISTORY'])==2

def test_notebook_task_rejects_unapproved_empty_search():
    import pytest
    code=notebook_cell(7).replace('SEARCH_PUBMED = False','SEARCH_PUBMED = True')
    with pytest.raises(ValueError,match='public, non-identifying query'):exec(compile(code,'notebook-task','exec'),{})
