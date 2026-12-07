"""End-to-end session permissions using fake model and real local MCP fixture."""
import json,os,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
import requests
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from terminal_workspace import TerminalWorkspace

def wait(url,p):
 for _ in range(160):
  if p.poll() is not None:raise RuntimeError('Service exited')
  try:urllib.request.urlopen(url,timeout=1);return
  except Exception:time.sleep(.1)
 raise TimeoutError('service not ready')
with tempfile.TemporaryDirectory(prefix='mb-approval-test-') as td:
 d=Path(td);marker=d/'marker';procs=[]
 try:
  base={**os.environ,'MW_DEMO':'0','PYTHONPATH':str(ROOT)+os.pathsep+str(ROOT/'tests')}
  model=subprocess.Popen([sys.executable,'-m','uvicorn','fake_model:app','--host','127.0.0.1','--port','9396'],cwd=ROOT,env=base,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);procs.append(model);wait('http://127.0.0.1:9396/health',model)
  cfg={'servers':{'fixture':{'command':sys.executable,'args':[str(ROOT/'tests/mcp_fixture_server.py'),str(marker)],'allow_tools':['record']}}}
  env={**base,'MW_PASSWORD':'terminal-test-password','MW_PROFILE':'gguf-e4b','MW_MODEL_URL':'http://127.0.0.1:9396','MW_DATA_DIR':str(d/'data'),'MW_MCP_CONFIG_JSON':json.dumps(cfg)}
  app=subprocess.Popen([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','8081','--no-access-log'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL);procs.append(app);wait('http://127.0.0.1:8081/health',app)
  s=requests.Session();s.trust_env=False;s.post('http://127.0.0.1:8081/api/login',json={'password':'terminal-test-password'}).raise_for_status()
  for _ in range(120):
   if s.get('http://127.0.0.1:8081/api/status').json().get('status')=='ready':break
   time.sleep(.1)
  else:raise RuntimeError('Model not ready')
  decisions=iter(['SESSION','SESSION','reject']);prompts=[];out=[]
  def decide(prompt):prompts.append(prompt);return next(decisions)
  t=TerminalWorkspace(s,confirm=decide,emit=out.append)
  assert not t.session_writes and not t.session_mcp
  t.run_task('Create a workspace file with fictional data');assert t.session_writes and len(prompts)==1
  path=d/'data/artifacts/fictional-note.md';assert path.exists();path.write_text('OLD CONTENT')
  t.new_chat();t.run_task('Create a workspace file with fictional data');assert path.read_text()=='42 fictional participants.' and len(prompts)==1
  assert any('AUTO-APPROVED' in x and '(overwrite)' in x for x in out)
  t.new_chat();t.run_task('Invoke MCP fixture with fictional data');assert t.session_mcp=={'fixture/record'} and marker.exists() and len(prompts)==2
  marker.unlink();t.new_chat();t.run_task('Invoke MCP fixture with fictional data');assert marker.exists() and len(prompts)==2
  t.revoke_approvals();assert not t.session_writes and not t.session_mcp
  marker.unlink();t.new_chat();t.run_task('Invoke MCP fixture with fictional data');assert not marker.exists() and len(prompts)==3
  fresh=TerminalWorkspace(s,confirm=decide,emit=out.append,resume=True);assert not fresh.session_writes and not fresh.session_mcp
  print('PASS: session write and MCP scopes, auto-approved overwrite/call, revocation and reset (fake model).')
 finally:
  for p in reversed(procs):
   p.terminate()
   try:p.wait(timeout=8)
   except subprocess.TimeoutExpired:p.kill();p.wait()
