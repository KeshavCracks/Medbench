"""MCP stdio + fake model + actual local app + terminal, fictional data only."""
import importlib.util,json,os,subprocess,sys,tempfile,time,urllib.request
from pathlib import Path
import requests
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
if not importlib.util.find_spec('mcp'):raise SystemExit('Install requirements-mcp.txt first')
import terminal_workspace as tw
from mcp_tools import parse_config

def start(cmd,env):return subprocess.Popen(cmd,env=env,cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def wait(url,p):
 for _ in range(160):
  if p.poll() is not None:raise RuntimeError('Server exited')
  try:urllib.request.urlopen(url,timeout=1);return
  except Exception:time.sleep(.1)
 raise TimeoutError('server not ready')
with tempfile.TemporaryDirectory(prefix='mw-mcp-test-') as tmp:
 d=Path(tmp);marker=d/'marker';model=start([sys.executable,'-m','uvicorn','fake_model:app','--app-dir',str(root/'tests'),'--host','127.0.0.1','--port','9396'],os.environ.copy());app=None
 try:
  wait('http://127.0.0.1:9396/health',model)
  cfg={'servers':{'fixture':{'command':sys.executable,'args':[str(root/'tests'/'mcp_fixture_server.py'),str(marker)],'allow_tools':['record']}}};parse_config(cfg)
  env={**os.environ,'MW_PASSWORD':'terminal-test-password','MW_PROFILE':'gguf-e4b','MW_MODEL_URL':'http://127.0.0.1:9396','MW_DATA_DIR':str(d/'data'),'MW_MCP_CONFIG_JSON':json.dumps(cfg)}
  app=start([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','8081','--no-access-log'],env);wait('http://127.0.0.1:8081/health',app)
  session=requests.Session();session.trust_env=False;session.post(tw.BASE+'/api/login',json={'password':'terminal-test-password'}).raise_for_status()
  for _ in range(100):
   if session.get(tw.BASE+'/api/status').json().get('status')=='ready':break
   time.sleep(.1)
  else:raise RuntimeError('Fake model not ready')
  out=[];answers=iter(['no','APPROVE']);terminal=tw.TerminalWorkspace(session,confirm=lambda _:next(answers),emit=out.append)
  terminal.run_task('Invoke MCP fixture with fictional data')
  assert not marker.exists() and terminal.chat['messages'][-1]['status']=='done'
  terminal.run_task('Invoke MCP fixture with fictional data')
  assert marker.read_text()=='fictional marker' and terminal.chat['messages'][-1]['status']=='done'
  assert any('MCP tool approval required: fixture/record' in x for x in out)
  assert any('fictional marker' in x for x in out)
  assert any('not sandboxed' in x for x in out)
  assert 'Rejected.' in out and 'Approved.' in out
  print('PASS: fake model -> local agent -> real MCP stdio server, terminal exact reject/approve.')
 finally:
  for p in [app,model]:
   if p:
    p.terminate()
    try:p.wait(timeout=10)
    except subprocess.TimeoutExpired:p.kill();p.wait()
