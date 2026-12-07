"""Experimental notebook-native Medbench UI using Jupyter widget comms.

The notebook browser transports widget content through the Jupyter server to
the kernel. Kernel API calls go to the loopback app. Public PubMed searches,
when approved, send the chosen query to NCBI.
"""
import html, io, os, threading, time, uuid
from pathlib import Path
import ipywidgets as w
from IPython.display import display

BASE='http://127.0.0.1:8081'
HEADERS={'X-Workbench-Request':'1'}

def safe(s):return html.escape(str(s),quote=True)

class NotebookWorkspace:
    def __init__(self, client):
        self.client=client;self.lock=threading.RLock();self.busy=False;self.jid=None;self.pending=None
        self.chats=[]
        self.chat={'id':uuid.uuid4().hex,'title':'Notebook chat','messages':[],'uploads':[], 'events':[], 'sources':[], 'documentExcerpts':[], 'evidenceStatus':None,'query':'','searchOn':False,'draft':''}
        self.header=w.HTML('<h2>Medbench · notebook workspace</h2><p>Experimental · synthetic/public data only · verify every result. Runtime storage is temporary and unencrypted.</p>')
        self.conversation=w.HTML();self.activity=w.HTML();self.status=w.HTML('<p>Ready.</p>')
        self.prompt=w.Textarea(description='Task',placeholder='Ask the agent or describe a goal…',layout=w.Layout(width='100%',height='90px'))
        self.search=w.Checkbox(value=False,description='Approve a public PubMed search')
        self.query=w.Text(description='Query',placeholder='Public, non-identifying query only',layout=w.Layout(width='100%'))
        self.upload=w.FileUpload(accept='.pdf,.txt,.md,.png,.jpg,.jpeg,.wav,.mp3,.m4a,.ogg,.webm',multiple=True,description='Attach files')
        self.attachments=w.HTML();self.artifacts=w.HTML();self.approval=w.HTML();self.evidence=w.HTML()
        self.send=w.Button(description='Run task',button_style='primary');self.stop=w.Button(description='Stop task',disabled=True)
        self.approve=w.Button(description='Approve once',button_style='success',disabled=True);self.reject=w.Button(description='Reject',button_style='danger',disabled=True)
        self.selector=w.Dropdown(description='Chat',options=[]);self.new_chat=w.Button(description='New chat');self.confirm_reset=w.Text(description='Type DELETE',placeholder='Only to clear entire workspace');self.reset=w.Button(description='Clear workspace',button_style='danger');
        self.clear_files=w.Button(description='Clear selected files');self.backup=w.Button(description='Export backup');self.restore=w.FileUpload(accept='.zip',multiple=False,description='Restore backup')
        self.send.on_click(self._start);self.stop.on_click(self._stop);self.approve.on_click(lambda _:self._decide(True));self.reject.on_click(lambda _:self._decide(False));self.clear_files.on_click(self._clear_files);self.backup.on_click(self._backup)
        self.new_chat.on_click(self._new_chat);self.reset.on_click(self._reset);self.selector.observe(self._select_chat,names='value')
        self.upload.observe(self._uploaded,names='value');self.restore.observe(self._restored,names='value')
        try:
            existing=self._api('get','/api/chats').json().get('chats',[])
            if existing and isinstance(existing[-1],dict):
                self.chats=existing;self.chat=self.chats[-1]
            self.chat['messages']=[dict(m,status='error',text='Previous task interrupted. Run it again.') if m.get('status')=='running' else m for m in self.chat.get('messages',[])]
            self.query.value=self.chat.get('query','');self.search.value=bool(self.chat.get('searchOn',False))
        except Exception as exc:self._note('Could not restore chat: '+str(exc)[:180])
        if not self.chats:self.chats=[self.chat]
        self._refresh_selector();self._render();self._list_artifacts();self._render_evidence()
        self.widget=w.VBox([self.header,w.HBox([self.selector,self.new_chat]),self.conversation,self.status,self.activity,self.attachments,self.artifacts,self.evidence,self.approval,w.HBox([self.approve,self.reject]),self.prompt,self.search,self.query,w.HBox([self.upload,self.clear_files,self.send,self.stop,self.backup,self.restore]),w.HBox([self.confirm_reset,self.reset])])
    def _api(self,method,path,**kw):
        with self.lock:
            r=getattr(self.client,method)(BASE+path,headers=HEADERS,timeout=kw.pop('timeout',25),**kw);r.raise_for_status();return r
    def _note(self,text):self.status.value='<p>'+safe(text)+'</p>'
    def _save(self):
        self.chat['query']=self.query.value;self.chat['searchOn']=self.search.value
        self._api('put','/api/chats',json={'chats':self.chats})
    def _refresh_selector(self):
        selected_id=self.chat['id']
        self.selector.unobserve(self._select_chat,names='value')
        try:
            self.selector.options=[(str(c.get('title','Chat'))[:65],c['id']) for c in self.chats]
            self.selector.value=selected_id
        finally:self.selector.observe(self._select_chat,names='value')
    def _select_chat(self,change):
        if not change.get('new') or self.busy:return
        selected=next((c for c in self.chats if c.get('id')==change['new']),None)
        if selected is not None:
            self.chat=selected;self.query.value=self.chat.get('query','');self.search.value=bool(self.chat.get('searchOn',False));self._render();self._render_evidence()
    def _new_chat(self,_):
        if self.busy:return self._note('Finish the current task first.')
        if len(self.chats)>=100:return self._note('Maximum 100 chats.')
        try:self._save()
        except Exception:return self._note('Could not save the current chat.')
        self.chat={'id':uuid.uuid4().hex,'title':'New chat','messages':[],'uploads':[],'events':[],'sources':[],'documentExcerpts':[],'evidenceStatus':None,'query':'','searchOn':False,'draft':''}
        self.chats.append(self.chat);self.query.value='';self.search.value=False;self._refresh_selector();self._render();self._render_evidence()
        try:self._save()
        except Exception:self._note('Could not save the new chat.')
    def _reset(self,_):
        if self.busy:return self._note('Finish the current task first.')
        if self.confirm_reset.value!='DELETE':return self._note('To permanently clear all chats, attachments and files, type DELETE first.')
        try:
            self._api('delete','/api/workspace');self.confirm_reset.value='';self.chats=[]
            self.chat={'id':uuid.uuid4().hex,'title':'New chat','messages':[],'uploads':[],'events':[],'sources':[],'documentExcerpts':[],'evidenceStatus':None,'query':'','searchOn':False,'draft':''}
            self.chats=[self.chat];self._refresh_selector();self._render();self._render_evidence();self._list_artifacts();self._note('Workspace cleared. Backups saved elsewhere were not deleted.')
        except Exception as exc:self._note('Could not clear workspace: '+str(exc)[:180])
    def _render(self):
        blocks=[]
        for m in self.chat.get('messages',[]):
            blocks.append('<div style="border-left:3px solid #a3c9b8;padding:8px;margin:8px 0;white-space:pre-wrap"><b>'+('You' if m.get('role')=='user' else 'Medbench')+'</b><br>'+safe(m.get('text',''))+'</div>')
        self.conversation.value=''.join(blocks) or '<p>Start a research task below.</p>'
        self.attachments.value='<p>Selected attachments: '+(', '.join(safe(f.get('name','')) for f in self.chat.get('uploads',[])) or 'none')+'</p>'
    def _list_artifacts(self):
        try:
            names=self._api('get','/api/artifacts').json().get('files',[])
            self.artifacts.value='<p>Workspace files: '+(', '.join(safe(x.get('name','')) for x in names) or 'none')+'</p>'
        except Exception:self.artifacts.value='<p>Could not list workspace files.</p>'
    def _render_evidence(self):
        sources=self.chat.get('sources',[]);excerpts=self.chat.get('documentExcerpts',[])
        rows=[]
        for item in sources:
            ident=str(item.get('id',''))
            label=safe(item.get('title','Untitled'))+' · PMID '+safe(ident)
            rows.append('<li><a href="https://pubmed.ncbi.nlm.nih.gov/'+ident+'/" target="_blank" rel="noopener noreferrer">'+label+'</a></li>' if ident.isdigit() else '<li>'+label+'</li>')
        docs=''.join('<details><summary>'+safe(x.get('name','Document'))+'</summary><pre style="white-space:pre-wrap">'+safe(x.get('text',''))+'</pre></details>' for x in excerpts)
        self.evidence.value=('<p><b>Retrieved sources:</b> verify claims independently.</p><ul>'+''.join(rows)+'</ul>' if rows else '')+docs
    def _restored(self,change):
        if self.busy:return self._note('Finish the task before restoring.')
        values=change.get('new') or ()
        if isinstance(values,dict):values=values.values()
        for item in values:
            try:
                self._api('post','/api/backup/restore',files={'backup':(item['name'],io.BytesIO(bytes(item['content'])),'application/zip')},timeout=90)
                existing=self._api('get','/api/chats').json().get('chats',[])
                if existing:self.chats=existing;self.chat=self.chats[-1]
                self._refresh_selector();self._render();self._list_artifacts();self._render_evidence();self._note('Backup restored into the empty workspace.')
            except Exception as exc:self._note('Restore failed. Check the backup and ensure the workspace is empty: '+str(exc)[:180])
        self.restore.value=()
    def _clear_files(self,_):
        if self.busy:return self._note('Finish the current task first.')
        self.chat['uploads']=[];self._render()
        try:self._save()
        except Exception:self._note('Could not save the updated selection.')
    def _uploaded(self,change):
        if self.busy:return self._note('Finish the current task before attaching files.')
        values=change.get('new') or ()
        if isinstance(values,dict):values=values.values()
        for item in values:
            if len(self.chat['uploads'])>=5:self._note('Maximum five attachments.');break
            try:
                name=item['name'];body=bytes(item['content']);mime=item.get('type') or 'application/octet-stream'
                result=self._api('post','/api/upload',files={'file':(name,io.BytesIO(body),mime)},timeout=90).json()
                self.chat['uploads'].append(result)
            except Exception as exc:self._note('Upload failed: '+str(exc)[:180])
        self._render()
        try:self._save()
        except Exception:self._note('Could not save attachment selection.')
        self.upload.value=()
    def _start(self,_):
        if self.busy:return
        text=self.prompt.value.strip();query=self.query.value.strip()
        if not text:return self._note('Enter a task first.')
        if self.search.value and not query:return self._note('Enter a public, non-identifying PubMed query.')
        history=[{'role':m['role'],'content':m['text']} for m in self.chat['messages'] if m.get('status')=='done'][-6:]
        payload={'message':text,'file_ids':[f['id'] for f in self.chat['uploads']],'research':self.search.value,'search_query':query,'history':history}
        try:
            self.jid=self._api('post','/api/tasks',json=payload).json()['id']
        except Exception as exc:return self._note('Could not start: '+str(exc)[:180])
        self.busy=True;self.send.disabled=True;self.selector.disabled=True;self.new_chat.disabled=True;self.stop.disabled=False;self.prompt.value=''
        self.chat['title']=self.chat.get('title') if self.chat['messages'] else text[:65]
        self._refresh_selector()
        self.chat['messages'].extend([{'role':'user','text':text,'status':'done'},{'role':'assistant','text':'Working…','status':'running'}]);self._render();self._note('Task running on the remote runtime.')
        try:self._save()
        except Exception:self._note('Task started but chat could not be saved.')
        threading.Thread(target=self._poll,daemon=True).start()
    def _poll(self):
        try:
            while True:
                job=self._api('get','/api/tasks/'+self.jid).json()
                self.chat['events']=job.get('events',[]);self.chat['sources']=job.get('sources',[]);self.chat['documentExcerpts']=job.get('document_excerpts',[]);self.chat['evidenceStatus']=job.get('evidence_status')
                self.activity.value='<p><b>Activity:</b> '+safe(' · '.join(e.get('text','') for e in self.chat['events'][-6:]))+'</p>'
                p=job.get('pending_approval')
                if p and (not self.pending or p.get('id')!=self.pending.get('id')):
                    self.pending=p;self.approval.value='<h3>Approve workspace '+('replacement' if p.get('overwrite') else 'file')+'?</h3><p>'+safe(p.get('name'))+'</p><pre style="white-space:pre-wrap">'+safe(p.get('content'))+'</pre>'+('<details><summary>Existing content</summary><pre style="white-space:pre-wrap">'+safe(p.get('previous_content'))+'</pre></details>' if p.get('overwrite') else '')
                    self.approve.disabled=False;self.reject.disabled=False
                if not p and self.pending:self._clear_approval()
                if job['status']!='running':break
                time.sleep(2)
            result=job.get('answer','') if job['status']=='done' else ('Task stopped.' if job['status']=='cancelled' else 'Task failed: '+job.get('error','Unknown error'))
            self.chat['messages'][-1].update(text=result,status=job['status'],sources=job.get('sources',[]),transcript=job.get('transcript',''))
            self._render();self._list_artifacts();self._render_evidence();self._clear_approval();self._note('Finished. Verify the answer and sources.')
            self._save()
        except Exception as exc:
            self.chat['messages'][-1].update(text='Connection or task error: '+str(exc)[:180],status='error');self._render();self._clear_approval();self._note('Task status unavailable; check the runtime.')
        finally:self.busy=False;self.send.disabled=False;self.selector.disabled=False;self.new_chat.disabled=False;self.stop.disabled=True
    def _clear_approval(self):self.pending=None;self.approval.value='';self.approve.disabled=True;self.reject.disabled=True
    def _decide(self,approved):
        if not self.pending or not self.jid:return
        try:self._api('post','/api/tasks/'+self.jid+'/approval',json={'approval_id':self.pending['id'],'approved':approved});self._clear_approval()
        except Exception as exc:self._note('Approval failed: '+str(exc)[:180])
    def _stop(self,_):
        if self.jid:
            try:self._api('post','/api/tasks/'+self.jid+'/stop');self._note('Stop requested; an active model step may finish first.')
            except Exception as exc:self._note('Stop failed: '+str(exc)[:180])
    def _backup(self,_):
        if self.busy:return self._note('Finish or stop the task before export.')
        try:
            self._save();data=self._api('get','/api/backup',timeout=90).content
            folder=Path('/kaggle/working') if Path('/kaggle/working').is_dir() else Path.cwd()
            path=folder/('medworkbench-backup-'+uuid.uuid4().hex[:12]+'.zip')
            fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            with os.fdopen(fd,'wb') as out:out.write(data)
            self._note('Unencrypted backup saved to '+str(path)+'. Download it from the notebook file browser; do not publish it.')
        except Exception as exc:self._note('Backup failed: '+str(exc)[:180])

def show(client):
    workspace=NotebookWorkspace(client);display(workspace.widget);return workspace
