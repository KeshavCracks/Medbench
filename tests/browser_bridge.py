"""End-to-end local browser -> relay -> gateway -> FAKE model, no tunnel or GPU."""
import os, subprocess,sys,tempfile,time,urllib.request,json,socket
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1]
def start(cmd,env):return subprocess.Popen(cmd,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,cwd=root)
def wait(url,proc):
 for _ in range(200):
  if proc.poll() is not None:raise RuntimeError('Process exited '+str(proc.returncode))
  try:urllib.request.urlopen(url,timeout=1);return
  except Exception:time.sleep(.1)
 raise RuntimeError('Server not ready: '+url)
with tempfile.TemporaryDirectory(prefix='mw-bridge-') as data:
 for port in (9496,9497,9498,8496):
  with socket.socket() as check:
   check.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);check.bind(('127.0.0.1',port))
 ps=[]
 try:
  base={**os.environ,'PYTHONPATH':str(root)+os.pathsep+str(root/'tests')}
  def spawn(cmd,env):
   proc=start(cmd,env);ps.append(proc);return proc
  model=spawn([sys.executable,'-m','uvicorn','fake_model:app','--host','127.0.0.1','--port','9496'],base);wait('http://127.0.0.1:9496/health',model)
  gateway=spawn([sys.executable,'-m','uvicorn','model_bridge:build_from_env','--factory','--host','127.0.0.1','--port','9497','--no-access-log'],{**base,'MW_BRIDGE_MODE':'gateway','MW_GATEWAY_KEY':'A'*48,'MW_GATEWAY_MODEL_URL':'http://127.0.0.1:9496'})
  for _ in range(100):
   try:
    import requests
    if requests.get('http://127.0.0.1:9497/health',headers={'Authorization':'Bearer '+'A'*48},timeout=1).status_code==200:break
   except Exception:time.sleep(.1)
  else:raise RuntimeError('Gateway not ready')
  relay=spawn([sys.executable,'-m','uvicorn','bridge_relay_fixture:app','--host','127.0.0.1','--port','9498','--no-access-log'],base);wait('http://127.0.0.1:9498/health',relay)
  env={**base,'MW_PASSWORD':'local-test-password-only','MW_PROFILE':'gguf-e4b','MW_MODEL_URL':'http://127.0.0.1:9498','MW_MODEL_KEY':'B'*48,'MW_DATA_DIR':data}
  app=spawn([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','8496','--no-access-log'],env);wait('http://127.0.0.1:8496/health',app)
  with sync_playwright() as p:
   browser=p.chromium.launch(headless=True,args=['--no-sandbox']);page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.goto('http://127.0.0.1:8496',wait_until='networkidle');page.locator('#p').fill('local-test-password-only');page.get_by_role('button',name='Continue').click()
   expect(page.locator('#modelStatus')).to_contain_text('ready',timeout=15000)
   page.locator('#prompt').fill('Create a workspace file with fictional data');page.locator('#send').click()
   expect(page.locator('#approvalPanel')).to_contain_text('fictional-note.md',timeout=20000)
   assert not (Path(data)/'artifacts'/'fictional-note.md').exists()
   page.get_by_role('button',name='Approve once').click()
   expect(page.locator('.agent-message')).to_contain_text('TEST STUB ONLY',timeout=20000)
   assert (Path(data)/'artifacts'/'fictional-note.md').read_text()=='42 fictional participants.'
   assert not errors,errors
   browser.close()
  print('PASS: local browser -> relay -> gateway -> fake model -> local approval -> local file. No real tunnel.')
 finally:
  for proc in reversed(ps):
   proc.terminate()
   try:proc.wait(timeout=8)
   except subprocess.TimeoutExpired:proc.kill();proc.wait()
