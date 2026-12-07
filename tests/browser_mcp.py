"""Local browser -> fake model -> real local MCP server, not a GPU or tunnel test."""
import json,os,socket,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
root=Path(__file__).resolve().parents[1]
def start(cmd,env):return subprocess.Popen(cmd,cwd=root,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def wait(url,p):
 for _ in range(150):
  if p.poll() is not None:raise RuntimeError('Server exited')
  try:urllib.request.urlopen(url,timeout=1);return
  except Exception:time.sleep(.1)
 raise TimeoutError('Server not ready')
with tempfile.TemporaryDirectory(prefix='mw-mcp-browser-') as tmp:
 d=Path(tmp);marker=d/'marker';procs=[]
 try:
  for port in (9596,8596):
   with socket.socket() as check:check.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);check.bind(('127.0.0.1',port))
  base={**os.environ,'PYTHONPATH':str(root)+os.pathsep+str(root/'tests')}
  model=start([sys.executable,'-m','uvicorn','fake_model:app','--host','127.0.0.1','--port','9596'],base);procs.append(model);wait('http://127.0.0.1:9596/health',model)
  cfg={'servers':{'fixture':{'command':sys.executable,'args':[str(root/'tests'/'mcp_fixture_server.py'),str(marker)],'allow_tools':['record']}}}
  env={**base,'MW_PASSWORD':'local-test-password-only','MW_PROFILE':'gguf-e4b','MW_MODEL_URL':'http://127.0.0.1:9596','MW_DATA_DIR':str(d/'data'),'MW_MCP_CONFIG_JSON':json.dumps(cfg)}
  app=start([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','8596'],env);procs.append(app);wait('http://127.0.0.1:8596/health',app)
  with sync_playwright() as p:
   browser=p.chromium.launch(headless=True,args=['--no-sandbox']);page=browser.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
   page.goto('http://127.0.0.1:8596',wait_until='networkidle');page.locator('#p').fill('local-test-password-only');page.get_by_role('button',name='Continue').click()
   expect(page.locator('#modelStatus')).to_contain_text('ready',timeout=15000)
   page.locator('#prompt').fill('Invoke MCP fixture with fictional data');page.locator('#send').click()
   panel=page.locator('#approvalPanel');expect(panel).to_contain_text('fixture/record',timeout=25000);expect(panel).to_contain_text('fictional marker');expect(panel).to_contain_text('not sandboxed')
   assert not marker.exists();page.get_by_role('button',name='Reject').click()
   expect(page.locator('.agent-message')).to_contain_text('TEST STUB ONLY',timeout=20000);assert not marker.exists()
   page.locator('#prompt').fill('Invoke MCP fixture with fictional data');page.locator('#send').click()
   expect(panel).to_contain_text('fixture/record',timeout=25000);page.get_by_role('button',name='Approve once').click()
   expect(page.locator('.agent-message').last).to_contain_text('TEST STUB ONLY',timeout=25000)
   assert marker.read_text()=='fictional marker' and not errors,errors
   page.evaluate("renderApproval({id:'escape-test',kind:'mcp',name:'fixture/record',content:'before\\u202eafter'})")
   assert r'\u202e' in panel.inner_text()
   browser.close()
  print('PASS: browser exact MCP approval reject/approve with local fake model and real MCP stdio server.')
 finally:
  for proc in reversed(procs):
   proc.terminate()
   try:proc.wait(timeout=8)
   except subprocess.TimeoutExpired:proc.kill();proc.wait()
