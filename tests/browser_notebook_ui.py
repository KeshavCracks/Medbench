"""Local JupyterLab browser smoke; fake model, no Kaggle, tunnel or PHI."""
import json, os, re, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
root=Path(__file__).resolve().parents[1]
def wait(url,proc):
 for _ in range(200):
  if proc.poll() is not None:raise RuntimeError('server exited: '+str(proc.returncode))
  try:
   urllib.request.urlopen(url,timeout=1);return
  except Exception:time.sleep(.1)
 raise RuntimeError('server startup timed out')
def start(cmd,**kw):return subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,**kw)
with tempfile.TemporaryDirectory(prefix='mw-jupyter-smoke-') as d:
 d=Path(d);(d/'runtime').mkdir();(d/'data').mkdir()
 source=f"import sys, requests\nsys.path.insert(0,{str(root)!r})\nimport notebook_ui\nclient=requests.Session(); client.trust_env=False\nclient.post('http://127.0.0.1:8081/api/login',json={{'password':'local-only-test-password'}}).raise_for_status()\nworkspace=notebook_ui.show(client)"
 nb={'cells':[{'cell_type':'code','execution_count':None,'metadata':{},'outputs':[],'source':source.splitlines(keepends=True)}], 'metadata':{'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'},'language_info':{'name':'python'}},'nbformat':4,'nbformat_minor':5}
 (d/'smoke.ipynb').write_text(json.dumps(nb))
 model=start([sys.executable,'-m','uvicorn','fake_model:app','--app-dir',str(root/'tests'),'--host','127.0.0.1','--port','9096'])
 app=None;jupyter=None
 try:
  wait('http://127.0.0.1:9096/health',model)
  env={**os.environ,'MW_PASSWORD':'local-only-test-password','MW_PROFILE':'gguf-e4b','MW_MODEL_URL':'http://127.0.0.1:9096','MW_DATA_DIR':str(d/'data')}
  app=start([sys.executable,'-m','uvicorn','app:app','--app-dir',str(root),'--host','127.0.0.1','--port','8081'],env=env);wait('http://127.0.0.1:8081/health',app)
  jupyter=start([sys.executable,'-m','jupyterlab','--no-browser','--ip=127.0.0.1','--port=8893','--ServerApp.token=','--ServerApp.password=','--ServerApp.allow_root=True','--ServerApp.root_dir='+str(d)],cwd=str(d),env={**os.environ,'JUPYTER_RUNTIME_DIR':str(d/'runtime')})
  wait('http://127.0.0.1:8893/api',jupyter)
  with sync_playwright() as p:
   browser=p.chromium.launch(headless=True,args=['--no-sandbox']);page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.goto('http://127.0.0.1:8893/lab/tree/smoke.ipynb',wait_until='domcontentloaded',timeout=90000)
   cell=page.locator('.jp-Notebook .jp-CodeCell').first;expect(cell).to_be_visible(timeout=90000);expect(page.get_by_role('button',name=re.compile(r'Python 3 .* Idle'))).to_be_visible(timeout=90000);cell.click();page.get_by_role('button',name='Run this cell and advance (Shift+Enter)').click()

   try: expect(page.get_by_text('Medbench · notebook workspace')).to_be_visible(timeout=25000)
   except Exception:
    print('CELL OUTPUT:',page.locator('.jp-Notebook').inner_text()[:8000]);raise
   with page.expect_file_chooser() as fc:page.get_by_role('button',name='Attach files').click()
   fc.value.set_files({'name':'fictional.txt','mimeType':'text/plain','buffer':b'Fictional: 42 participants.'})
   expect(page.get_by_text('Selected attachments: fictional.txt')).to_be_visible(timeout=15000)
   prompt=page.get_by_placeholder('Ask the agent or describe a goal…');prompt.fill('Create a workspace file with fictional data');page.get_by_role('button',name='Run task').click()
   expect(page.get_by_text('Approve workspace file?')).to_be_visible(timeout=30000)
   assert not (d/'data'/'artifacts'/'fictional-note.md').exists()
   page.get_by_role('button',name='Approve once').click()
   expect(page.get_by_text('TEST STUB ONLY',exact=False)).to_be_visible(timeout=30000)
   expect(page.get_by_text('Workspace files: fictional-note.md')).to_be_visible(timeout=10000)
   page.get_by_role('button',name='New chat').click()
   expect(page.get_by_text('Start a research task below.')).to_be_visible(timeout=10000)
   page.get_by_role('combobox',name='Chat').select_option(label='Create a workspace file with fictional data')
   expect(page.get_by_text('TEST STUB ONLY',exact=False)).to_be_visible(timeout=10000)
   page.get_by_role('button',name='Export backup').click();expect(page.get_by_text('Unencrypted backup saved',exact=False)).to_be_visible(timeout=10000)
   import zipfile
   backup=next(d.glob('medworkbench-backup-*.zip'))
   with zipfile.ZipFile(backup) as z:assert 'artifacts/fictional-note.md' in z.namelist();assert any(n.startswith('uploads/') for n in z.namelist())
   page.get_by_placeholder('Only to clear entire workspace').fill('DELETE');page.get_by_role('button',name='Clear workspace',exact=True).click()
   expect(page.get_by_text('Workspace cleared.',exact=False)).to_be_visible(timeout=10000)
   assert not (d/'data'/'artifacts'/'fictional-note.md').exists()
   # Widget file inputs may be hidden; upload via the input in its widget.
   with page.expect_file_chooser() as fc:page.get_by_role('button',name='Restore backup').click()
   fc.value.set_files(str(backup))
   expect(page.get_by_text('Backup restored into the empty workspace.')).to_be_visible(timeout=15000)
   expect(page.get_by_text('Workspace files: fictional-note.md')).to_be_visible(timeout=10000)
   assert not errors,errors
   browser.close();print('PASS local JupyterLab browser: widget task, approval, artifact, backup, clear, restore (fake model).')
 finally:
  for proc in [jupyter,app,model]:
   if proc:
    proc.terminate()
    try:proc.wait(timeout=10)
    except subprocess.TimeoutExpired:proc.kill();proc.wait()
