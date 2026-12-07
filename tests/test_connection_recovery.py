import sys
from pathlib import Path
import pytest,requests
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import terminal_workspace as t
import doctor

def test_terminal_retries_status_get_not_post(monkeypatch):
    workspace=object.__new__(t.TerminalWorkspace);calls=[];events=[];workspace.emit=events.append
    def api(method,path,**kw):
        calls.append((method,path))
        if len(calls)==1:raise requests.ConnectionError('test')
        class Reply:
            def json(self):return {'status':'running'}
        return Reply()
    workspace.api=api;monkeypatch.setattr(t.time,'sleep',lambda _:None)
    assert workspace.task_status('abc')['status']=='running'
    assert calls==[('get','/api/tasks/abc'),('get','/api/tasks/abc')]
    assert 'no task or approval is repeated' in events[0]

def test_terminal_does_not_retry_auth_error(monkeypatch):
    workspace=object.__new__(t.TerminalWorkspace);calls=[];workspace.emit=lambda _:None
    response=requests.Response();response.status_code=401
    def api(*a,**k):calls.append(1);raise requests.HTTPError(response=response)
    workspace.api=api
    with pytest.raises(requests.HTTPError):workspace.task_status('abc')
    assert len(calls)==1

def test_doctor_health_retries_and_does_not_disclose_secrets(capsys):
    class Session:
        trust_env=True
        def __init__(self):self.calls=[]
        def get(self,url,**kw):
            self.calls.append((url,kw))
            class R:status_code=503 if len(self.calls)==1 else 200
            return R()
    http=Session();secret='A'*48;origin='https://test.trycloudflare.com'
    assert doctor.check_remote(origin,secret,session=http,wait=lambda _:None)
    assert len(http.calls)==2 and all(x[1]['allow_redirects'] is False for x in http.calls)
    output=capsys.readouterr().out
    assert secret not in output and origin not in output and http.trust_env is False
