"""Experimental authenticated model gateway and local relay; synthetic data only.

Gateway is a bounded single-job queue in front of a loopback model. The relay
translates the app's synchronous non-streaming request into short HTTPS polls,
so slow inference doesn't need one long Cloudflare request. No MCP or PHI safety.
"""
import asyncio
import base64
import hmac
import json
import os
import re
import secrets
import threading
import time
from urllib.parse import urlsplit

import requests
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response

MAX_BODY=24*1024*1024
MAX_RESPONSE=4*1024*1024
MODEL_PATH='/v1/chat/completions'
JOB_PATH='/bridge/jobs'
HOSTNAME=re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.trycloudflare\.com\Z')
JOB_ID=re.compile(r'[0-9a-f]{32}\Z')
POLL_SECONDS=2
RELAY_DEADLINE=580
COMPLETED_TTL=120


def check_token(token):
    if not isinstance(token,str) or len(token)<32 or len(token)>256 or not token.isascii() or not re.fullmatch(r'[A-Za-z0-9_-]+',token):
        raise ValueError('Token must be 32–256 ASCII URL-safe characters; generate a random token.')
    return token


def tunnel_origin(url):
    try:
        u=urlsplit(url)
        if (u.scheme!='https' or not u.hostname or not HOSTNAME.fullmatch(u.hostname) or u.netloc!=u.hostname
            or u.username or u.password or u.path not in ('','/') or u.query or u.fragment):raise ValueError()
        return 'https://'+u.hostname
    except Exception:raise ValueError('Expected an HTTPS trycloudflare.com origin without path, port, user info, query, or fragment.') from None


def local_origin(url):
    try:
        u=urlsplit(url)
        if u.scheme!='http' or u.hostname!='127.0.0.1' or u.username or u.password or not u.port or u.path not in ('','/') or u.query or u.fragment:raise ValueError()
        return 'http://127.0.0.1:'+str(u.port)
    except Exception:raise ValueError('Model origin must be an HTTP 127.0.0.1 address with port.') from None


def _session():
    s=requests.Session();s.trust_env=False;return s


def authenticated(request,token):
    value=request.headers.get('authorization','')
    if not hmac.compare_digest(value.encode('utf-8'),('Bearer '+token).encode('ascii')):
        raise HTTPException(401,'Unauthorized',headers={'WWW-Authenticate':'Bearer'})


def create_gateway(token,model_url='http://127.0.0.1:9098',session=None):
    token=check_token(token);base=local_origin(model_url);http=session or _session()
    service=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    jobs={};guard=threading.Lock()
    def purge():
        now=time.monotonic()
        for key,job in list(jobs.items()):
            if job['state']!='running' and now-job['finished']>COMPLETED_TTL:del jobs[key]
    def worker(jid,raw):
        try:
            response=forward(http,base+MODEL_PATH,raw,{})
            state={'state':'done','status':response.status_code,'body':base64.b64encode(response.body).decode('ascii')}
        except Exception:state={'state':'error','status':502}
        with guard:
            if jid in jobs:jobs[jid].update(state,finished=time.monotonic())
    @service.get('/health')
    def health(request:Request):
        authenticated(request,token)
        try:
            r=http.get(base+'/health',timeout=(3,5),allow_redirects=False)
            if r.status_code!=200:raise ValueError()
            return {'status':'ready'}
        except Exception:raise HTTPException(503,'Model unavailable') from None
    @service.post(JOB_PATH,status_code=202)
    async def submit(request:Request):
        authenticated(request,token);raw=await validated_body(request)
        with guard:
            purge()
            if len(jobs)>=1:raise HTTPException(429,'Model busy; retrieve or wait for previous job')
            jid=secrets.token_hex(16);jobs[jid]={'state':'running'}
            threading.Thread(target=worker,args=(jid,raw),daemon=True).start()
        return {'id':jid}
    @service.get(JOB_PATH+'/{jid}')
    def status(jid:str,request:Request):
        authenticated(request,token)
        if not JOB_ID.fullmatch(jid):raise HTTPException(404,'Job not found')
        with guard:
            purge();job=jobs.get(jid)
            if not job:raise HTTPException(404,'Job not found')
            return {k:v for k,v in job.items() if k!='finished'}
    @service.delete(JOB_PATH+'/{jid}')
    def delete(jid:str,request:Request):
        authenticated(request,token)
        if not JOB_ID.fullmatch(jid):raise HTTPException(404,'Job not found')
        with guard:
            purge();job=jobs.get(jid)
            if not job:raise HTTPException(404,'Job not found')
            if job['state']=='running':raise HTTPException(409,'An active model step cannot be interrupted here')
            del jobs[jid]
        return {'ok':True}
    return service


def create_relay(local_token,remote_token,remote_url,session=None):
    local_token=check_token(local_token);remote_token=check_token(remote_token)
    base=tunnel_origin(remote_url);http=session or _session();headers={'Authorization':'Bearer '+remote_token}
    service=FastAPI(docs_url=None,redoc_url=None,openapi_url=None)
    @service.get('/health')
    def health():
        try:
            r=http.get(base+'/health',headers=headers,timeout=(5,8),allow_redirects=False)
            if r.status_code!=200:raise ValueError()
            return {'status':'ready'}
        except Exception:raise HTTPException(503,'Remote model unavailable') from None
    @service.post(MODEL_PATH)
    async def completions(request:Request):
        authenticated(request,local_token);raw=await validated_body(request)
        return await asyncio.to_thread(poll_remote,http,base,headers,raw)
    return service


def poll_remote(http,base,headers,raw):
    jid=None;done=False
    try:
        with http.post(base+JOB_PATH,data=raw,headers={**headers,'Content-Type':'application/json'},timeout=(10,25),allow_redirects=False,stream=True) as r:
            if r.status_code!=202:raise ValueError('Gateway rejected job')
            body=limited_response(r,8192)
        response=json.loads(body);jid=response.get('id')
        if not isinstance(jid,str) or not JOB_ID.fullmatch(jid):raise ValueError('Invalid job ID')
        deadline=time.monotonic()+RELAY_DEADLINE
        while time.monotonic()<deadline:
            time.sleep(POLL_SECONDS)
            # Polling is safe to retry; submissions are intentionally never retried.
            try:
                with http.get(base+JOB_PATH+'/'+jid,headers=headers,timeout=(10,20),allow_redirects=False,stream=True) as r:
                    if r.status_code in (429,500,502,503,504):continue
                    if r.status_code!=200:raise ValueError('Gateway job unavailable')
                    result=json.loads(limited_response(r,MAX_RESPONSE*2))
            except requests.RequestException:continue
            state=result.get('state')
            if state=='running':continue
            done=True
            if state!='done':raise ValueError('Model step failed')
            status=result.get('status')
            if not isinstance(status,int) or status<200 or status>599:raise ValueError('Invalid status')
            payload=base64.b64decode(result.get('body',''),validate=True)
            if len(payload)>MAX_RESPONSE:raise ValueError('Response too large')
            return Response(content=payload,status_code=status,media_type='application/json',headers={'Cache-Control':'no-store'})
        raise HTTPException(504,'Model step timed out; it may still finish on the remote runtime')
    except HTTPException:raise
    except Exception:raise HTTPException(502,'Model or gateway connection failed') from None
    finally:
        if jid and done:
            try:http.delete(base+JOB_PATH+'/'+jid,headers=headers,timeout=(5,10),allow_redirects=False)
            except requests.RequestException:pass


async def validated_body(request):
    if request.headers.get('content-type','').split(';',1)[0].strip().lower()!='application/json':raise HTTPException(415,'JSON required')
    try:
        if int(request.headers.get('content-length','0'))>MAX_BODY:raise HTTPException(413,'Request too large')
    except ValueError:raise HTTPException(400,'Invalid Content-Length') from None
    chunks=[];size=0
    async for chunk in request.stream():
        size+=len(chunk)
        if size>MAX_BODY:raise HTTPException(413,'Request too large')
        chunks.append(chunk)
    raw=b''.join(chunks)
    try:body=json.loads(raw)
    except (ValueError,UnicodeDecodeError):raise HTTPException(400,'Invalid JSON') from None
    if not isinstance(body,dict) or body.get('stream',False) is not False:raise HTTPException(400,'Only non-streaming JSON completion requests are supported')
    return raw


def limited_response(response,limit):
    size=0;parts=[]
    for chunk in response.iter_content(65536):
        size+=len(chunk)
        if size>limit:raise ValueError('Response too large')
        parts.append(chunk)
    return b''.join(parts)


def forward(http,url,raw,headers):
    try:
        with http.post(url,data=raw,headers={**headers,'Content-Type':'application/json'},timeout=(10,610),allow_redirects=False,stream=True) as r:
            if 300<=r.status_code<400:raise ValueError('Unexpected redirect')
            content=limited_response(r,MAX_RESPONSE)
            if r.status_code>=400:return Response(content=b'{"error":"Model request failed"}',status_code=r.status_code,media_type='application/json')
            return Response(content=content,status_code=r.status_code,media_type='application/json',headers={'Cache-Control':'no-store'})
    except Exception:raise HTTPException(502,'Model connection failed') from None


def build_from_env():
    mode=os.environ.get('MW_BRIDGE_MODE')
    if mode=='gateway':return create_gateway(os.environ.get('MW_GATEWAY_KEY',''),os.environ.get('MW_GATEWAY_MODEL_URL','http://127.0.0.1:9098'))
    if mode=='relay':return create_relay(os.environ.get('MW_RELAY_KEY',''),os.environ.get('MW_GATEWAY_KEY',''),os.environ.get('MW_TUNNEL_URL',''))
    raise RuntimeError('MW_BRIDGE_MODE must be gateway or relay')
