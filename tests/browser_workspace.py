"""Browser test of action approval and portable backup against a fake local model."""
import os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
url='http://127.0.0.1:8096'
def start(cmd,env):return subprocess.Popen(cmd,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def wait(url,proc):
 for _ in range(100):
  if proc.poll() is not None:raise RuntimeError('server exited')
  try:urllib.request.urlopen(url+'/health',timeout=1);return
  except Exception:time.sleep(.1)
 raise RuntimeError('server did not start')
with tempfile.TemporaryDirectory(prefix='mw-browser-agent-') as data:
 model=start([sys.executable,'-m','uvicorn','tests.fake_model:app','--host','127.0.0.1','--port','9096'],os.environ.copy())
 # tests may not be a package; run from that directory instead.
 time.sleep(.5)
 if model.poll() is not None:
  model=start([sys.executable,'-m','uvicorn','fake_model:app','--app-dir','tests','--host','127.0.0.1','--port','9096'],os.environ.copy())
 try:
  wait('http://127.0.0.1:9096',model)
  env={**os.environ,'MW_PASSWORD':'local-test-password-only','MW_PROFILE':'gguf-e4b','MW_MODEL_URL':'http://127.0.0.1:9096','MW_DATA_DIR':data}
  app=start([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','8096'],env)
  try:
   wait(url,app)
   with sync_playwright() as p:
    b=p.chromium.launch(headless=True,args=['--no-sandbox']);page=b.new_page(accept_downloads=True);errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto(url,wait_until='networkidle');page.locator('#p').fill('local-test-password-only');page.get_by_role('button',name='Continue').click()
    expect(page.locator('#modelStatus')).to_contain_text('ready',timeout=15000)
    page.locator('#prompt').fill('Create a workspace file with fictional data');page.locator('#send').click()
    expect(page.locator('#approvalPanel')).to_contain_text('fictional-note.md',timeout=20000)
    assert not (Path(data)/'artifacts'/'fictional-note.md').exists()
    page.get_by_role('button',name='Approve once').click()
    expect(page.locator('.agent-message')).to_contain_text('TEST STUB ONLY',timeout=20000)
    page.locator('#topDocs').click();expect(page.locator('#artifactsList')).to_contain_text('fictional-note.md')
    page.locator('#closePanel').click();page.wait_for_timeout(1000)
    with page.expect_download() as download:page.locator('#exportBackup').click()
    path=Path(data)/'download.zip';download.value.save_as(path);backup_bytes=path.read_bytes();path.unlink()
    page.on('dialog',lambda d:d.accept());page.locator('#clearWorkspace').click();expect(page.locator('#welcome')).to_be_visible()
    page.locator('#backupInput').set_input_files({'name':'backup.zip','mimeType':'application/zip','buffer':backup_bytes})
    expect(page.locator('.user-message')).to_contain_text('Create a workspace file',timeout=15000)
    page.locator('#topDocs').click();expect(page.locator('#artifactsList')).to_contain_text('fictional-note.md')
    assert not errors,errors
    b.close();print('PASS: browser approved workspace write, saved artifact, export, clear and restore (fake model).')
  finally:app.terminate();app.wait(timeout=10)
 finally:model.terminate();model.wait(timeout=10)
