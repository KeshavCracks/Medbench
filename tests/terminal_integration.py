"""Terminal client integration against a local deterministic fake model, no GPU."""
import os,subprocess,sys,tempfile,time,urllib.request,zipfile
from pathlib import Path
import requests
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from terminal_workspace import TerminalWorkspace

def start(cmd,env):return subprocess.Popen(cmd,env=env,cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
def wait(url,p):
 for _ in range(150):
  if p.poll() is not None:raise RuntimeError('Server exited')
  try:urllib.request.urlopen(url,timeout=1);return
  except Exception:time.sleep(.1)
 raise TimeoutError('server not ready')
with tempfile.TemporaryDirectory(prefix='mw-terminal-test-') as tmp:
 d=Path(tmp);model=start([sys.executable,'-m','uvicorn','fake_model:app','--app-dir',str(root/'tests'),'--host','127.0.0.1','--port','9396'],os.environ.copy());app=None
 try:
  wait('http://127.0.0.1:9396/health',model)
  env={**os.environ,'MW_PASSWORD':'terminal-test-password','MW_PROFILE':'gguf-e4b','MW_MODEL_URL':'http://127.0.0.1:9396','MW_DATA_DIR':str(d/'data')}
  app=start([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','8081','--no-access-log'],env);wait('http://127.0.0.1:8081/health',app)
  s=requests.Session();s.trust_env=False;s.post('http://127.0.0.1:8081/api/login',json={'password':'terminal-test-password'}).raise_for_status()
  for _ in range(100):
   if s.get('http://127.0.0.1:8081/api/status').json().get('status')=='ready':break
   time.sleep(.1)
  else:raise RuntimeError('Fake model not ready')
  out=[];decisions=iter(['reject','APPROVE']);t=TerminalWorkspace(s,confirm=lambda _:next(decisions),emit=out.append)
  sample=d/'fictional.txt';sample.write_text('Fictional: 42 participants.');t.attach(sample)
  t.run_task('Create a workspace file with fictional data')
  artifact=d/'data'/'artifacts'/'fictional-note.md';assert not artifact.exists()
  t.run_task('Create a workspace file with fictional data');assert artifact.read_text()=='42 fictional participants.'
  assert len(t.chat['messages'])==4 and t.chat['messages'][-1]['status']=='done'
  assert 'fictional-note.md' in str(out) and 'Rejected.' in out and 'Approved.' in out
  dest=d/'backup.zip';t.backup(dest)
  with zipfile.ZipFile(dest) as z:assert 'artifacts/fictional-note.md' in z.namelist()
  try:t.backup(dest);raise AssertionError('Backup overwrote existing file')
  except FileExistsError:pass
  assert s.get('http://127.0.0.1:8081/api/chats').json()['chats'][-1]['messages'][-1]['status']=='done'
  resumed=TerminalWorkspace(s,confirm=lambda _: 'reject',emit=out.append,resume=True)
  assert resumed.chat['id']==t.chat['id'] and len(resumed.chat['messages'])==4 and len(resumed.chats)==1
  resumed.read_file('fictional-note.md');assert any('42 fictional participants.' in item for item in out)
  resumed.new_chat();assert len(resumed.chats)==2 and not resumed.chat['messages']
  resumed.select_chat(1);assert resumed.chat['id']==t.chat['id']
  try:resumed.read_file('../secret');raise AssertionError('Path traversal accepted')
  except ValueError:pass
  print('PASS: terminal attachment, reject/approve, local artifact, chat persistence, backup (fake model).')
 finally:
  for p in [app,model]:
   if p:
    p.terminate()
    try:p.wait(timeout=10)
    except subprocess.TimeoutExpired:p.kill();p.wait()
