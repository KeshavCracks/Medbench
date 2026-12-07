"""Local only: authenticated model gateway and polling relay, no real tunnel."""
import json,sys,time,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
from fastapi.testclient import TestClient
import model_bridge as b
TOKEN='A'*48;LOCAL='B'*48
class Response:
    def __init__(self,status=200,body=b'{"choices":[{"message":{"content":"fictional"}}]}'):
        self.status_code=status;self.body=body
    def __enter__(self):return self
    def __exit__(self,*_):pass
    def iter_content(self,_):yield self.body
class ModelStub:
    def __init__(self):self.calls=[];self.gate=None
    def get(self,url,**kw):self.calls.append(('get',url,kw));return Response()
    def post(self,url,**kw):
        self.calls.append(('post',url,kw))
        if self.gate:self.gate.wait(3)
        return Response()
class RemoteStub:
    def __init__(self,client):self.client=client;self.calls=[]
    def _request(self,method,url,**kw):
        self.calls.append((method,url,kw));path=url.replace('https://test.trycloudflare.com','')
        r=self.client.request(method,path,content=kw.get('data'),headers=kw.get('headers'))
        return Response(r.status_code,r.content)
    def get(self,url,**kw):return self._request('GET',url,**kw)
    def post(self,url,**kw):return self._request('POST',url,**kw)
    def delete(self,url,**kw):return self._request('DELETE',url,**kw)

def test_url_restrictions():
    assert b.tunnel_origin('https://test-123.trycloudflare.com/')=='https://test-123.trycloudflare.com'
    for url in ['http://test.trycloudflare.com','https://foo.trycloudflare.com.evil.test','https://u@foo.trycloudflare.com','https://foo.trycloudflare.com:443','https://foo.trycloudflare.com/path','https://localhost','https://foo.trycloudflare.com?x=1']:
        with pytest.raises(ValueError):b.tunnel_origin(url)
    for url in ['http://example.com:9098','http://localhost:9098','http://127.0.0.1:9098/path']:
        with pytest.raises(ValueError):b.local_origin(url)
    with pytest.raises(ValueError):b.check_token('weak')

def test_gateway_job_auth_limits_and_single_running():
    model=ModelStub();model.gate=threading.Event();client=TestClient(b.create_gateway(TOKEN,'http://127.0.0.1:9098',model));h={'Authorization':'Bearer '+TOKEN}
    assert client.get('/health').status_code==401 and client.get('/health',headers=h).status_code==200
    assert client.get('/v1/models',headers=h).status_code==404
    assert client.post(b.JOB_PATH,json={'messages':[]}).status_code==401
    assert client.post(b.JOB_PATH,headers=h,json={'stream':True}).status_code==400
    first=client.post(b.JOB_PATH,headers=h,json={'messages':[]});assert first.status_code==202
    jid=first.json()['id'];assert client.get(b.JOB_PATH+'/'+jid,headers=h).json()['state']=='running'
    assert client.post(b.JOB_PATH,headers=h,json={}).status_code==429
    assert client.delete(b.JOB_PATH+'/'+jid,headers=h).status_code==409
    model.gate.set()
    for _ in range(100):
        result=client.get(b.JOB_PATH+'/'+jid,headers=h).json()
        if result['state']!='running':break
        time.sleep(.01)
    assert result['state']=='done' and result['status']==200
    assert client.delete(b.JOB_PATH+'/'+jid,headers=h).status_code==200
    assert client.get(b.JOB_PATH+'/'+jid,headers=h).status_code==404
    assert model.calls[-1][1]=='http://127.0.0.1:9098'+b.MODEL_PATH and model.calls[-1][2]['allow_redirects'] is False

def test_relay_polls_with_separate_credentials_and_deletes(monkeypatch):
    monkeypatch.setattr(b,'POLL_SECONDS',.001)
    model=ModelStub();gateway=TestClient(b.create_gateway(TOKEN,'http://127.0.0.1:9098',model));remote=RemoteStub(gateway)
    client=TestClient(b.create_relay(LOCAL,TOKEN,'https://test.trycloudflare.com',remote));h={'Authorization':'Bearer '+LOCAL}
    assert client.get('/health').status_code==200
    assert client.post(b.MODEL_PATH,json={'messages':[]}).status_code==401
    r=client.post(b.MODEL_PATH,headers=h,json={'messages':[]});assert r.status_code==200 and 'fictional' in r.text
    assert [x[0] for x in remote.calls].count('POST')==1 and remote.calls[-1][0]=='DELETE'
    assert all(x[2].get('headers',{}).get('Authorization')=='Bearer '+TOKEN for x in remote.calls)
    assert all(x[2].get('allow_redirects') is False for x in remote.calls)
    assert all(LOCAL not in str(x[2]) for x in remote.calls)

def test_relay_submit_not_retried_after_network_failure(monkeypatch):
    class Failed(RemoteStub):
        def post(self,url,**kw):
            import requests
            self.calls.append(('POST',url,kw));raise requests.ConnectionError('test')
    remote=Failed(None);client=TestClient(b.create_relay(LOCAL,TOKEN,'https://test.trycloudflare.com',remote))
    r=client.post(b.MODEL_PATH,headers={'Authorization':'Bearer '+LOCAL},json={})
    assert r.status_code==502 and len(remote.calls)==1 and TOKEN not in r.text

def test_gateway_content_limits():
    model=ModelStub();client=TestClient(b.create_gateway(TOKEN,'http://127.0.0.1:9098',model));h={'Authorization':'Bearer '+TOKEN}
    assert client.post(b.JOB_PATH,headers=h,content='x').status_code==415
    assert client.post(b.JOB_PATH,headers={**h,'Content-Type':'application/json'},content=b'{').status_code==400
    assert client.post(b.JOB_PATH,headers={**h,'Content-Type':'application/json','Content-Length':str(b.MAX_BODY+1)},content=b'{}').status_code==413

def test_relay_polls_repeatedly_while_model_step_runs(monkeypatch):
    monkeypatch.setattr(b,'POLL_SECONDS',.01)
    model=ModelStub();model.gate=threading.Event()
    gateway=TestClient(b.create_gateway(TOKEN,'http://127.0.0.1:9098',model));remote=RemoteStub(gateway)
    client=TestClient(b.create_relay(LOCAL,TOKEN,'https://test.trycloudflare.com',remote))
    timer=threading.Timer(.15,model.gate.set);timer.start()
    try:r=client.post(b.MODEL_PATH,headers={'Authorization':'Bearer '+LOCAL},json={'messages':[]})
    finally:timer.join()
    assert r.status_code==200
    assert len([c for c in remote.calls if c[0]=='GET' and b.JOB_PATH in c[1]])>=2
    assert len([c for c in remote.calls if c[0]=='POST'])==1

def test_relay_retries_transient_poll_status_without_resubmitting(monkeypatch):
    monkeypatch.setattr(b,'POLL_SECONDS',.001)
    model=ModelStub();gateway=TestClient(b.create_gateway(TOKEN,'http://127.0.0.1:9098',model))
    class Transient(RemoteStub):
        def __init__(self,c):super().__init__(c);self.failed=False
        def get(self,url,**kw):
            if b.JOB_PATH+'/' in url and not self.failed:
                self.failed=True;self.calls.append(('GET',url,kw));return Response(503,b'gateway unavailable')
            return super().get(url,**kw)
    remote=Transient(gateway);client=TestClient(b.create_relay(LOCAL,TOKEN,'https://test.trycloudflare.com',remote))
    result=client.post(b.MODEL_PATH,headers={'Authorization':'Bearer '+LOCAL},json={'messages':[]})
    assert result.status_code==200 and remote.failed
    assert [r[0] for r in remote.calls].count('POST')==1
