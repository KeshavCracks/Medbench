import os,time,sys
os.environ['MW_DEMO']='1'
sys.path.insert(0,os.path.abspath(os.path.join(os.path.dirname(__file__),'..')))
from fastapi.testclient import TestClient
import app
H={'X-Workbench-Request':'1'}

def test_status_and_csrf():
    c=TestClient(app.app)
    assert c.get('/api/status').json()['demo'] is True
    assert c.post('/api/tasks',json={'message':'hi'}).status_code==403

def test_upload_and_task():
    c=TestClient(app.app)
    f=c.post('/api/upload',headers=H,files={'file':('sample.txt',b'Synthetic data.', 'text/plain')})
    assert f.status_code==200
    r=c.post('/api/tasks',headers=H,json={'message':'Organize this sample','file_ids':[f.json()['id']]})
    assert r.status_code==200
    for _ in range(100):
        j=c.get('/api/tasks/'+r.json()['id']).json()
        if j['status']!='running':break
        time.sleep(.01)
    assert j['status']=='done' and 'Demo mode' in j['answer']
    assert any('Read extracted' in e['text'] for e in j['events'])

def test_bad_inputs():
    c=TestClient(app.app)
    assert c.post('/api/tasks',headers=H,json={'message':'find','research':True}).status_code==400
    assert c.post('/api/tasks',headers=H,json={'message':'find','file_ids':['made-up']}).status_code==400
    assert c.post('/api/upload',headers=H,files={'file':('evil.exe',b'a')}).status_code==400

def test_pubmed_parsing(monkeypatch):
    class Response:
        def __init__(self,kind):self.kind=kind;self.content=b'<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>123</PMID><Article><ArticleTitle>Example</ArticleTitle><Abstract><AbstractText>Example abstract</AbstractText></Abstract></Article></MedlineCitation></PubmedArticle></PubmedArticleSet>'
        def raise_for_status(self):pass
        def json(self):return {'esearchresult':{'idlist':['123']}}
    monkeypatch.setattr(app.requests,'get',lambda url,**kw:Response(url))
    monkeypatch.setattr(app.time,'sleep',lambda x:None)
    results=app.pubmed_search('nonidentifying query')
    assert results[0]['url']=='https://pubmed.ncbi.nlm.nih.gov/123/'
    assert results[0]['abstract']=='Example abstract'

def test_gguf_adapter_serializes_multimodal(monkeypatch,tmp_path):
    monkeypatch.setattr(app,'DEMO',False)
    monkeypatch.setattr(app,'PROFILE','gguf-e4b')
    monkeypatch.setitem(app.state,'status','ready')
    image=tmp_path/'test.png';image.write_bytes(b'fake-png')
    audio=tmp_path/'test.wav';audio.write_bytes(b'fake-wav')
    sent={}
    class Response:
        def raise_for_status(self):pass
        def json(self):return {'choices':[{'message':{'content':'test result'}}]}
    def fake_post(url,**kw):
        sent.update(url=url,**kw)
        return Response()
    monkeypatch.setattr(app.LOCAL_HTTP,'post',fake_post)
    assert app.generate('synthetic question',image=image,audio=audio)=='test result'
    parts=sent['json']['messages'][0]['content']
    assert [p['type'] for p in parts]==['image_url','text','input_audio']
    assert parts[0]['image_url']['url'].startswith('data:image/png;base64,')
    assert parts[2]['input_audio']['format']=='wav'


def test_static_assets_are_not_cached():
    c=TestClient(app.app)
    for path in ('/static/style.css?v=20261206-agent3','/static/app.js?v=20261206-agent3'):
        response=c.get(path)
        assert response.status_code==200
        assert response.headers.get('cache-control')=='no-store'
    html=c.get('/').text
    assert '/static/style.css?v=20261206-agent3' in html
    assert '/static/app.js?v=20261206-agent3' in html

def test_logo_is_served_in_workspace():
    c=TestClient(app.app)
    html=c.get('/').text
    assert '/static/logo-mark.png?v=brand3' in html
    assert 'href="#spark"' not in html
    assert c.get('/static/logo-mark.png?v=brand3').status_code==200

def test_gguf_task_executes_approved_tools_end_to_end(monkeypatch):
    import json
    monkeypatch.setattr(app,'DEMO',False)
    monkeypatch.setattr(app,'PROFILE','gguf-e4b')
    monkeypatch.setitem(app.state,'status','ready')
    monkeypatch.setattr(app,'PASSWORD','test')
    searches=[]
    monkeypatch.setattr(app,'pubmed_search',lambda q:(searches.append(q) or [{'id':'123','title':'Test','abstract':'abstract','url':'https://pubmed.ncbi.nlm.nih.gov/123/'}]))
    doc={'id':'chosen','name':'sample.txt','kind':'document','text':'[File: sample.txt] 42 participants','notice':''}
    app.files['chosen']=doc
    calls=[]
    class Resp:
        def __init__(self,msg):self.msg=msg
        def raise_for_status(self):pass
        def json(self):return {'choices':[{'message':self.msg}]}
    def post(url,**kwargs):
        msgs=kwargs['json']['messages'];calls.append(msgs.copy())
        if len(calls)==1:return Resp({'content':None,'tool_calls':[{'id':'1','type':'function','function':{'name':'read_document','arguments':json.dumps({'file_id':'chosen'})}},{'id':'2','type':'function','function':{'name':'search_pubmed','arguments':'{\"query\":\"rewritten but ignored\"}'}}]})
        return Resp({'content':'The document says 42 participants. PMID 123.'})
    monkeypatch.setattr(app.LOCAL_HTTP,'post',post)
    c=TestClient(app.app);r=c.post('/api/login',json={'password':'test'});assert r.status_code==200
    r=c.post('/api/tasks',headers=H,json={'message':'Review study and find papers','research':True,'search_query':'public asthma research','file_ids':['chosen']});assert r.status_code==200
    for _ in range(100):
        j=c.get('/api/tasks/'+r.json()['id']).json()
        if j['status']!='running':break
        time.sleep(.01)
    assert j['status']=='done' and '42' in j['answer'] and searches==['public asthma research']
    assert any('Agent read' in e['text'] for e in j['events']) and j['sources'][0]['id']=='123'
    assert len(calls)==2 and any(x.get('role')=='tool' for x in calls[1])
    app.files.pop('chosen',None)

def test_speech_transcriber_is_local_and_cached(monkeypatch):
    import types
    calls=[]
    class FakeWhisper:
        def __init__(self,*a,**k):calls.append(('load',a,k))
        def transcribe(self,path,**k):calls.append(('transcribe',path));return [types.SimpleNamespace(text='  test speech ')],None
    monkeypatch.setitem(sys.modules,'faster_whisper',types.SimpleNamespace(WhisperModel=FakeWhisper))
    monkeypatch.setattr(app,'whisper_model',None)
    assert app.transcribe_speech('/tmp/synthetic.wav')=='test speech'
    assert app.transcribe_speech('/tmp/synthetic.wav')=='test speech'
    assert [c[0] for c in calls]==['load','transcribe','transcribe']

def test_citation_warning_is_limited_and_flags_obvious_mismatches():
    sources=[{'id':'123'}];docs=[{'name':'study.txt'}]
    assert not app.check_citation_warnings('Study supports this [PMID 123]',sources,docs)
    warnings=app.check_citation_warnings('Source: page 1; PMID 999',sources,docs)
    assert len(warnings)==2 and '999' in warnings[0] and 'no PDF' in warnings[1]
    assert not app.check_citation_warnings('page 1 [PMID 123]',sources,[{'name':'study.pdf'}])

def test_model_endpoint_stays_on_runtime(monkeypatch):
    monkeypatch.setenv('MW_MODEL_URL','http://127.0.0.1:9098')
    assert app.model_endpoint()=='http://127.0.0.1:9098'
    for url in ('https://example.com','http://127.0.0.1.evil.com:9098','http://user:pass@127.0.0.1:9098','http://127.0.0.1:9098/path','http://127.0.0.1:9098?token=secret','http://127.0.0.1'):
        monkeypatch.setenv('MW_MODEL_URL',url)
        try:app.model_endpoint()
        except ValueError:pass
        else:raise AssertionError('Expected endpoint rejection')

def test_blank_pdf_warning_and_invalid_page_reference():
    import io
    from pypdf import PdfWriter
    pdf=PdfWriter();pdf.add_blank_page(width=200,height=200);buffer=io.BytesIO();pdf.write(buffer)
    c=TestClient(app.app)
    result=c.post('/api/upload',headers=H,files={'file':('blank.pdf',buffer.getvalue(),'application/pdf')})
    assert result.status_code==200
    assert 'No text extracted' in result.json()['notice']
    assert result.json()['pdf_page_count']==1
    warning=app.check_citation_warnings('Page 5 is cited.',[],[result.json()])
    assert warning and 'outside' in warning[0]
    assert not app.check_citation_warnings('page 1',[],[result.json()])

def test_unread_documents_and_unused_search_are_reported(monkeypatch):
    monkeypatch.setattr(app,'DEMO',False);monkeypatch.setattr(app,'PROFILE','gguf-e4b')
    monkeypatch.setitem(app.state,'status','ready');monkeypatch.setattr(app,'PASSWORD','test')
    doc={'id':'missed','name':'synthetic.txt','kind':'document','text':'42 fake participants','notice':''}
    app.files['missed']=doc
    class Resp:
        def raise_for_status(self):pass
        def json(self):return {'choices':[{'message':{'content':'A draft without tools.'}}]}
    monkeypatch.setattr(app.LOCAL_HTTP,'post',lambda *a,**k:Resp())
    monkeypatch.setattr(app,'pubmed_search',lambda q: (_ for _ in ()).throw(AssertionError('Unexpected search')))
    c=TestClient(app.app);assert c.post('/api/login',json={'password':'test'}).status_code==200
    r=c.post('/api/tasks',headers=H,json={'message':'Summarize','research':True,'search_query':'public study','file_ids':['missed']})
    for _ in range(100):
        task=c.get('/api/tasks/'+r.json()['id']).json()
        if task['status']!='running':break
        time.sleep(.01)
    assert task['status']=='done'
    assert 'did not read' in task['answer'] and 'not performed' in task['answer']
    assert task['evidence_status']=={'documents_selected':1,'documents_read':0,'pubmed_searched':False}
    app.files.pop('missed',None)

def test_image_validation_and_size_limits():
    import io
    from PIL import Image
    c=TestClient(app.app)
    image=io.BytesIO();Image.new('RGB',(16,16),'red').save(image,format='PNG')
    good=c.post('/api/upload',headers=H,files={'file':('synthetic.png',image.getvalue(),'image/png')})
    assert good.status_code==200 and good.json()['kind']=='image'
    mismatch=c.post('/api/upload',headers=H,files={'file':('fake.jpg',image.getvalue(),'image/jpeg')})
    assert mismatch.status_code==400 and 'do not match' in mismatch.json()['detail']
    corrupt=c.post('/api/upload',headers=H,files={'file':('corrupt.png',b'not an image','image/png')})
    assert corrupt.status_code==400
    too_large=c.post('/api/upload',headers=H,files={'file':('huge.txt',b'x'*(15*1024*1024+1),'text/plain')})
    assert too_large.status_code==400 and '15 MB' in too_large.json()['detail']

def test_audio_upload_converts_to_30_second_mono(monkeypatch):
    import io,wave,shutil,pytest
    if not shutil.which('ffmpeg'):pytest.skip('ffmpeg not installed')
    monkeypatch.setattr(app,'PROFILE','gguf-e4b')
    buf=io.BytesIO()
    with wave.open(buf,'wb') as wav:
        wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(16000);wav.writeframes(b'\0\0'*(31*16000))
    c=TestClient(app.app)
    r=c.post('/api/upload',headers=H,files={'file':('synthetic-silence.wav',buf.getvalue(),'audio/wav')})
    assert r.status_code==200 and r.json()['kind']=='audio'
    assert 'transcribed locally' in r.json()['notice']
    with wave.open(app.files[r.json()['id']]['path'],'rb') as wav:
        assert wav.getnchannels()==1 and wav.getframerate()==16000 and wav.getnframes()<=30*16000

def test_invalid_pdf_is_rejected():
    c=TestClient(app.app)
    r=c.post('/api/upload',headers=H,files={'file':('broken.pdf',b'not a pdf','application/pdf')})
    assert r.status_code==400 and 'Could not process' in r.json()['detail']

def test_demo_pdf_has_extractable_expected_content():
    from pathlib import Path
    pdf=(Path(__file__).resolve().parents[1]/'demo'/'fictional_study.pdf').read_bytes()
    c=TestClient(app.app)
    r=c.post('/api/upload',headers=H,files={'file':('fictional_study.pdf',pdf,'application/pdf')})
    assert r.status_code==200 and not r.json()['notice']
    item=app.files[r.json()['id']]
    assert '42 fictional adults' in item['text'] and '[File: fictional_study.pdf, page 1]' in item['text']

def test_login_throttle_and_recovery(monkeypatch):
    monkeypatch.setattr(app,'PASSWORD','a strong test password')
    now=[1000.0];monkeypatch.setattr(app.time,'monotonic',lambda:now[0]);app.login_failures.clear()
    c=TestClient(app.app)
    for _ in range(app.LOGIN_MAX_FAILURES):
        assert c.post('/api/login',json={'password':'incorrect'}).status_code==401
    assert c.post('/api/login',json={'password':'a strong test password'}).status_code==429
    now[0]+=app.LOGIN_WINDOW_SECONDS
    assert c.post('/api/login',json={'password':'a strong test password'}).status_code==200
    assert not app.login_failures

def test_26b_profile_uses_agent_and_local_transcription(monkeypatch):
    monkeypatch.setattr(app,'DEMO',False);monkeypatch.setattr(app,'PROFILE','gguf-26b-q3')
    monkeypatch.setenv('MW_CONTEXT_TOKENS','2048');monkeypatch.setitem(app.state,'status','ready');monkeypatch.setattr(app,'PASSWORD','test')
    app.files['sample26']={'id':'sample26','name':'study.txt','kind':'document','text':'Study had 42 adults','notice':''}
    app.files['speech26']={'id':'speech26','name':'audio.wav','kind':'audio','path':'/tmp/fake.wav','notice':''}
    monkeypatch.setattr(app,'transcribe_speech',lambda path:'synthetic voice transcript')
    seen=[]
    class Response:
        def raise_for_status(self):pass
        def json(self):return {'choices':[{'message':{'content':'Draft from a synthetic transcript.'}}]}
    def post(url,**kw):seen.append(kw['json']);return Response()
    monkeypatch.setattr(app.LOCAL_HTTP,'post',post)
    c=TestClient(app.app);assert c.post('/api/login',json={'password':'test'}).status_code==200
    r=c.post('/api/tasks',headers=H,json={'message':'Summarize audio','file_ids':['speech26']});assert r.status_code==200
    for _ in range(100):
        job=c.get('/api/tasks/'+r.json()['id']).json()
        if job['status']!='running':break
        time.sleep(.01)
    assert job['status']=='done' and job['transcript']=='synthetic voice transcript'
    assert seen[0]['max_tokens']==640 and 'synthetic voice transcript' in str(seen[0]['messages'])
    assert 'input_audio' not in str(seen[0]['messages']) and '2048 tokens' in job['answer']
    app.files.pop('sample26',None);app.files.pop('speech26',None)

def test_unretrieved_page_label_warns_but_not_claim_verification():
    pdf=[{'name':'study.pdf','pdf_page_count':4}]
    e=[{'name':'study.pdf','text':'[File: study.pdf, page 1]\nSynthetic text.'}]
    assert not app.check_citation_warnings('As on page 1.',[],pdf,e)
    warnings=app.check_citation_warnings('As on page 2.',[],pdf,e)
    assert any('not present' in w and '2' in w for w in warnings)
    assert app.check_citation_warnings('see page 1',[],[{'name':'study.txt'}],[])

def test_persisted_chats_and_uploaded_metadata_restore(monkeypatch,tmp_path):
    monkeypatch.setattr(app,'DATA',tmp_path)
    monkeypatch.setattr(app,'DEMO',True)
    c=TestClient(app.app)
    chat={'id':'test-chat','title':'Synthetic test','messages':[{'role':'user','text':'hello','status':'done'}]}
    assert c.put('/api/chats',headers=H,json={'chats':[chat]}).status_code==200
    assert c.get('/api/chats').json()['chats']==[chat]
    upload=c.post('/api/upload',headers=H,files={'file':('synthetic.txt',b'42 imaginary participants','text/plain')})
    assert upload.status_code==200
    fid=upload.json()['id']; original=app.files.pop(fid)
    app.restore_files()
    assert app.files[fid]['text']==original['text']
    assert (tmp_path/(fid+'.file.json')).stat().st_mode & 0o077 == 0
    assert c.delete('/api/workspace',headers=H).status_code==200
    assert c.get('/api/chats').json()['chats']==[]
    assert not list(tmp_path.iterdir())

def test_bad_chat_store_does_not_silently_overwrite(monkeypatch,tmp_path):
    monkeypatch.setattr(app,'DATA',tmp_path);monkeypatch.setattr(app,'DEMO',True)
    (tmp_path/'chats.json').write_text('broken')
    c=TestClient(app.app)
    assert c.get('/api/chats').status_code==500
    assert (tmp_path/'chats.json').read_text()=='broken'

def test_api_approval_once_end_to_end(monkeypatch,tmp_path):
    from workspace_tools import ArtifactStore
    monkeypatch.setattr(app,'artifact_store',ArtifactStore(tmp_path/'artifacts'))
    monkeypatch.setattr(app,'DEMO',False);monkeypatch.setattr(app,'PROFILE','gguf-e4b')
    monkeypatch.setattr(app,'PASSWORD','test');monkeypatch.setitem(app.state,'status','ready')
    import json
    class Resp:
        status_code=200
        def __init__(self,msg):self.msg=msg
        def raise_for_status(self):pass
        def json(self):return {'choices':[{'message':self.msg}]}
    def model(url,**kw):
        messages=kw['json']['messages']
        if any(x.get('role')=='tool' for x in messages):return Resp({'content':'The fictional file was processed.'})
        return Resp({'tool_calls':[{'id':'w','type':'function','function':{'name':'write_artifact','arguments':json.dumps({'name':'study.md','content':'42 fictional adults'})}}]})
    monkeypatch.setattr(app.LOCAL_HTTP,'post',model)
    c=TestClient(app.app);assert c.post('/api/login',json={'password':'test'}).status_code==200
    task=c.post('/api/tasks',headers=H,json={'message':'Save a fictional study note'}).json()['id']
    for _ in range(200):
        result=c.get('/api/tasks/'+task).json()
        if result.get('pending_approval'):break
        time.sleep(.01)
    a=result['pending_approval'];assert a['name']=='study.md' and a['content']=='42 fictional adults'
    assert not (tmp_path/'artifacts'/'study.md').exists()
    assert c.post('/api/tasks/'+task+'/approval',headers=H,json={'approval_id':a['id'],'approved':True}).status_code==200
    assert c.post('/api/tasks/'+task+'/approval',headers=H,json={'approval_id':a['id'],'approved':True}).status_code==409
    for _ in range(200):
        result=c.get('/api/tasks/'+task).json()
        if result['status']!='running':break
        time.sleep(.01)
    assert result['status']=='done' and c.get('/api/artifacts/study.md').text=='42 fictional adults'
    assert c.get('/api/artifacts').json()['files'][0]['name']=='study.md'

def test_backup_roundtrip_with_upload_chats_and_artifact(monkeypatch,tmp_path):
    from workspace_tools import ArtifactStore
    monkeypatch.setattr(app,'DATA',tmp_path);monkeypatch.setattr(app,'artifact_store',ArtifactStore(tmp_path/'artifacts'));monkeypatch.setattr(app,'DEMO',True)
    app.files.clear();app.jobs.clear()
    c=TestClient(app.app)
    chat={'id':'test','title':'Fictional','messages':[{'role':'user','text':'synthetic','status':'done'}], 'uploads':[]}
    assert c.put('/api/chats',headers=H,json={'chats':[chat]}).status_code==200
    up=c.post('/api/upload',headers=H,files={'file':('fake.txt',b'42 fictional adults','text/plain')}).json()
    assert app.artifact_store.write('note.md','public notes',lambda _:True)['status']=='written'
    backup=c.get('/api/backup');assert backup.status_code==200
    assert c.delete('/api/workspace',headers=H).status_code==200
    resp=c.post('/api/backup/restore',headers=H,files={'backup':('backup.zip',backup.content,'application/zip')})
    assert resp.status_code==200,resp.text
    assert c.get('/api/chats').json()['chats']==[chat]
    assert app.files[up['id']]['text'].endswith('42 fictional adults')
    assert c.get('/api/artifacts/note.md').text=='public notes'
    assert c.post('/api/backup/restore',headers=H,files={'backup':('backup.zip',backup.content,'application/zip')}).status_code==409

def test_backup_rejects_traversal_and_does_not_write(monkeypatch,tmp_path):
    import io,zipfile
    from workspace_tools import ArtifactStore
    monkeypatch.setattr(app,'DATA',tmp_path);monkeypatch.setattr(app,'artifact_store',ArtifactStore(tmp_path/'artifacts'));monkeypatch.setattr(app,'DEMO',True)
    app.files.clear();app.jobs.clear()
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w') as z:z.writestr('chats.json','[]');z.writestr('../escape.txt','bad')
    c=TestClient(app.app);r=c.post('/api/backup/restore',headers=H,files={'backup':('x.zip',b.getvalue(),'application/zip')})
    assert r.status_code==400 and not (tmp_path.parent/'escape.txt').exists()
    assert not list((tmp_path/'artifacts').iterdir())
