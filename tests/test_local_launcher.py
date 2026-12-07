"""Local launcher smoke tests; subprocesses mocked, no real tunnel."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
import local_workspace as launch
import terminal_workspace

class FakeProc:
    def __init__(self,cmd,**kw):self.cmd=cmd;self.kw=kw;self.dead=False
    def poll(self):return 0 if self.dead else None
    def terminate(self):self.dead=True
    def wait(self,timeout=None):self.dead=True;return 0
    def kill(self):self.dead=True
class Reply:
    ok=True
    def raise_for_status(self):pass
    def json(self):return {'status':'ready'}
class Session:
    trust_env=True
    def get(self,url,**kw):return Reply()
    def post(self,url,**kw):return Reply()
    def close(self):pass

def test_terminal_launch_binds_loopback_and_cleans_processes(monkeypatch,tmp_path,capsys):
    procs=[];called=[]
    def spawn(cmd,**kw):p=FakeProc(cmd,**kw);procs.append(p);return p
    monkeypatch.setenv('HOME',str(tmp_path));monkeypatch.setattr(launch,'free',lambda p:None)
    monkeypatch.setattr(launch.subprocess,'Popen',spawn);monkeypatch.setattr(launch.requests,'Session',Session)
    monkeypatch.setattr('builtins.input',lambda _: 'https://test.trycloudflare.com' if 'origin' in _ else '')
    secrets=iter(['A'*48,'local-workspace-pass-32-chars'])
    monkeypatch.setattr(launch.getpass,'getpass',lambda _:next(secrets))
    monkeypatch.setattr(terminal_workspace,'main',lambda **kw:called.append(kw))
    launch.run(terminal=True,resume=True,plain=True)
    assert len(procs)==2 and all(x.dead for x in procs)
    assert all('127.0.0.1' in p.cmd for p in procs)
    assert procs[0].kw['env']['MW_BRIDGE_MODE']=='relay'
    assert procs[1].kw['env']['MW_MODEL_URL']=='http://127.0.0.1:9098'
    assert called[0]['resume'] is True
    assert 'A'*48 not in capsys.readouterr().out

def test_invalid_remote_origin_starts_nothing(monkeypatch):
    spawned=[];monkeypatch.setattr('builtins.input',lambda _: 'http://localhost:8080')
    monkeypatch.setattr(launch.subprocess,'Popen',lambda *a,**k:spawned.append(a))
    with pytest.raises(ValueError):launch.run(terminal=True,plain=True)
    assert spawned==[]

def test_mcp_requires_explicit_confirmation_before_process(monkeypatch,tmp_path):
    import json,importlib.util
    if importlib.util.find_spec('mcp') is None:pytest.skip('optional MCP SDK not installed')
    cfg={'servers':{'fixture':{'command':sys.executable,'args':[],'allow_tools':['record']}}}
    path=tmp_path/'mcp.json';path.write_text(json.dumps(cfg));spawned=[]
    monkeypatch.setattr('builtins.input',lambda _: 'no')
    monkeypatch.setattr(launch.subprocess,'Popen',lambda *a,**k:spawned.append(a))
    with pytest.raises(ValueError,match='not enabled'):launch.run(terminal=True,mcp_config=str(path),plain=True)
    assert spawned==[]

def test_launcher_does_not_inherit_accidental_mcp_configuration(monkeypatch,tmp_path):
    procs=[]
    def spawn(cmd,**kw):p=FakeProc(cmd,**kw);procs.append(p);return p
    monkeypatch.setenv('HOME',str(tmp_path));monkeypatch.setenv('MW_MCP_CONFIG_JSON','untrusted-inherited-value')
    monkeypatch.setattr(launch,'free',lambda p:None);monkeypatch.setattr(launch.subprocess,'Popen',spawn);monkeypatch.setattr(launch.requests,'Session',Session)
    monkeypatch.setattr('builtins.input',lambda _: 'https://test.trycloudflare.com' if 'origin' in _ else '')
    secrets=iter(['A'*48,'local-workspace-pass-32-chars']);monkeypatch.setattr(launch.getpass,'getpass',lambda _:next(secrets))
    monkeypatch.setattr(terminal_workspace,'main',lambda **kw:0)
    launch.run(terminal=True,plain=True)
    assert 'MW_MCP_CONFIG_JSON' not in procs[1].kw['env']


def test_tui_launch_and_cleanup(monkeypatch,tmp_path):
    pytest.importorskip('textual')
    import tui_workspace
    procs=[];called=[]
    def spawn(cmd,**kw):p=FakeProc(cmd,**kw);procs.append(p);return p
    monkeypatch.setenv('HOME',str(tmp_path));monkeypatch.setattr(launch,'free',lambda p:None)
    monkeypatch.setattr(launch.subprocess,'Popen',spawn);monkeypatch.setattr(launch.requests,'Session',Session)
    monkeypatch.setattr('builtins.input',lambda _: 'https://test.trycloudflare.com' if 'origin' in _ else '')
    secrets=iter(['A'*48,'local-workspace-pass-32-chars']);monkeypatch.setattr(launch.getpass,'getpass',lambda _:next(secrets))
    monkeypatch.setattr(tui_workspace,'main',lambda **kw:called.append(kw))
    launch.run(terminal=True,resume=True)
    assert all(p.dead for p in procs) and called[0]['resume'] is True

def test_no_tui_dependency_fails_before_start(monkeypatch):
    spawned=[]
    monkeypatch.setattr(launch.importlib.util,'find_spec',lambda _:None)
    monkeypatch.setattr(launch.subprocess,'Popen',lambda *a,**k:spawned.append(a))
    with pytest.raises(RuntimeError,match='requirements-tui'):launch.run(terminal=True)
    assert not spawned
