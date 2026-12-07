"""Optional local terminal client for the Medbench web/agent backend.

Start local_workspace.py first. Public/fictional data only. This is not yet a
full coding agent: only the server's existing bounded tools are available.
"""
import argparse
import getpass
import mimetypes
import os
import sys
import time
import uuid
from pathlib import Path
from urllib.parse import quote
import requests

BASE='http://127.0.0.1:8081'
HEADERS={'X-Workbench-Request':'1'}
MAX_TASK_SECONDS=1000

def safe_terminal(value):
    # Escape terminal control sequences and invisible bidirectional controls in untrusted content.
    return ''.join(('\\u%04x'%ord(ch)) if ((ord(ch)<32 and ch not in '\n\t') or 0x7f<=ord(ch)<=0x9f or ord(ch) in range(0x202a,0x202f) or ord(ch) in range(0x2066,0x206a)) else ch for ch in str(value))

class TerminalWorkspace:
    def __init__(self,client,confirm=input,emit=print,resume=False):
        self.client=client;self.confirm=confirm;self.emit=lambda text:emit(safe_terminal(text))
        # Ephemeral, opt-in, local client state; never persisted with chats.
        self.session_writes=False;self.session_mcp=set()
        self.chats=self.api('get','/api/chats').json().get('chats',[])
        if resume and self.chats:
            self.chat=self.chats[-1]
            for m in self.chat.get('messages',[]):
                if m.get('status')=='running':m.update(status='error',text='Previous task status is unavailable; it may still be running on the server.')
            self.emit('Resumed last saved chat: '+str(self.chat.get('title','Chat')))
            for m in self.chat.get('messages',[])[-6:]:self.emit(('You: ' if m.get('role')=='user' else 'Medbench: ')+str(m.get('text','')))
        else:
            if len(self.chats)>=100:raise RuntimeError('Chat limit reached. Export and clear old chats in the browser.')
            self.chat={'id':uuid.uuid4().hex,'title':'Terminal chat','messages':[],'uploads':[], 'events':[], 'sources':[], 'documentExcerpts':[], 'evidenceStatus':None,'query':'','searchOn':False,'draft':''}
            self.chats.append(self.chat)
        self.save()
    def api(self,method,path,**kw):
        r=getattr(self.client,method)(BASE+path,headers=HEADERS,timeout=kw.pop('timeout',30),**kw);r.raise_for_status();return r
    def task_status(self,jid,retry_seconds=45):
        # Only status GETs are retried: POST task and approval actions are never replayed.
        deadline=time.monotonic()+retry_seconds;announced=False
        while True:
            try:return self.api('get','/api/tasks/'+jid,timeout=5).json()
            except requests.RequestException as exc:
                response=getattr(exc,'response',None)
                if response is not None and response.status_code not in (429,500,502,503,504):raise
                if time.monotonic()>=deadline:raise
                if not announced:self.emit('Local connection interrupted; retrying task status (no task or approval is repeated).');announced=True
                time.sleep(2)
    def save(self):self.api('put','/api/chats',json={'chats':self.chats})
    def attach(self,path):
        if len(self.chat['uploads'])>=5:raise ValueError('Maximum five attachments.')
        path=Path(path).expanduser()
        if not path.is_file():raise ValueError('Attachment is not a file.')
        if path.stat().st_size>15*1024*1024:raise ValueError('Attachment exceeds 15 MB.')
        with path.open('rb') as f:item=self.api('post','/api/upload',files={'file':(path.name,f,mimetypes.guess_type(path.name)[0] or 'application/octet-stream')},timeout=90).json()
        self.chat['uploads'].append(item);self.save();self.emit('Attached: '+item['name'])
    def clear_attachments(self):self.chat['uploads']=[];self.save();self.emit('Attachment selection cleared. Uploaded files remain in runtime storage.')
    def chat_list(self):
        for i,chat in enumerate(self.chats,1):
            self.emit(str(i)+('. * ' if chat is self.chat else '.   ')+str(chat.get('title','Chat')))
    def select_chat(self,index):
        if index<1 or index>len(self.chats):raise ValueError('No chat with that number; run :chats.')
        self.save();self.chat=self.chats[index-1]
        self.emit('Selected: '+str(self.chat.get('title','Chat')))
        for m in self.chat.get('messages',[])[-6:]:self.emit(('You: ' if m.get('role')=='user' else 'Medbench: ')+str(m.get('text','')))
    def new_chat(self):
        if len(self.chats)>=100:raise ValueError('Maximum 100 chats. Export and clear old chats first.')
        self.save();self.chat={'id':uuid.uuid4().hex,'title':'Terminal chat','messages':[], 'uploads':[], 'events':[], 'sources':[], 'documentExcerpts':[], 'evidenceStatus':None,'query':'','searchOn':False,'draft':''}
        self.chats.append(self.chat);self.save();self.emit('Started a new chat.')
    def read_file(self,name):
        if not name or '/' in name or '\\' in name:raise ValueError('Enter a flat workspace filename.')
        text=self.api('get','/api/artifacts/'+quote(name,safe='')).text
        self.emit('--- '+name+' ---\n'+text+'\n--- End file ---')
    def file_list(self):
        files=self.api('get','/api/artifacts').json()['files']
        self.emit('Workspace files: '+(', '.join(f['name'] for f in files) or 'none'))
    def backup(self,path):
        self.save();data=self.api('get','/api/backup',timeout=90).content;target=Path(path).expanduser()
        fd=os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        try:
            with os.fdopen(fd,'wb') as f:f.write(data)
        except Exception:
            target.unlink(missing_ok=True);raise
        self.emit('Unencrypted backup saved to '+str(target)+'.')
    def research(self,query):
        query=query.strip()
        if len(query)>300:raise ValueError('Query exceeds 300 characters.')
        self.chat['query']=query;self.chat['searchOn']=bool(query);self.save()
        self.emit(('Approved PubMed query: '+query) if query else 'PubMed search disabled.')
    def approval_status(self):
        self.emit('Session auto-approval: workspace writes '+('ON (includes overwrites)' if self.session_writes else 'OFF')+'; MCP tools: '+(', '.join(sorted(self.session_mcp)) or 'none')+'. Use :revoke-approvals to turn all off.')
    def revoke_approvals(self):
        self.session_writes=False;self.session_mcp.clear();self.emit('Session auto-approvals revoked.')
    def run_task(self,text):
        text=text.strip()
        if not text:return
        if len(text)>4000:raise ValueError('Task exceeds 4000 characters.')
        history=[{'role':m['role'],'content':m['text']} for m in self.chat['messages'] if m.get('status')=='done'][-6:]
        payload={'message':text,'file_ids':[f['id'] for f in self.chat['uploads']],'research':self.chat['searchOn'],'search_query':self.chat['query'],'history':history}
        r=self.api('post','/api/tasks',json=payload).json();jid=r['id']
        if not self.chat['messages']:self.chat['title']=text[:65]
        self.chat['messages'].append({'role':'user','text':text,'status':'done'})
        reply={'role':'assistant','text':'Working…','status':'running'};self.chat['messages'].append(reply);self.save()
        self.emit('Working; Ctrl+C requests a stop after the current model step.')
        seen=set();shown=0;deadline=time.monotonic()+MAX_TASK_SECONDS
        try:
            while True:
                if time.monotonic()>deadline:
                    self.api('post','/api/tasks/'+jid+'/stop');reply.update(text='Task timed out; the current model step may still finish.',status='error');self.save();self.emit(reply['text']);return
                job=self.task_status(jid);events=job.get('events',[])
                for e in events[shown:]:self.emit('  · '+str(e.get('text','')))
                shown=len(events);p=job.get('pending_approval')
                if p and p['id'] not in seen:
                    seen.add(p['id']);is_mcp=p.get('kind')=='mcp'
                    kind=p.get('kind'); name=str(p.get('name',''))
                    recognized=kind in ('mcp','write_artifact') and bool(name)
                    auto=recognized and ((is_mcp and name in self.session_mcp) or (kind=='write_artifact' and self.session_writes))
                    if auto:
                        self.emit('AUTO-APPROVED for this client session: '+('MCP '+name if is_mcp else 'workspace write '+name+(' (overwrite)' if p.get('overwrite') else ''))+'\nComplete proposed '+('arguments' if is_mcp else 'content')+':\n'+str(p.get('content','')))
                        decision=True
                    else:
                        self.emit(('\nMCP tool approval required: ' if is_mcp else '\nFile approval required: ')+name)
                        if is_mcp:self.emit('WARNING: this trusted local server is not sandboxed and may access files, network, or perform other actions.')
                        self.emit(('--- Complete tool arguments ---\n' if is_mcp else '--- Proposed complete content ---\n')+str(p.get('content',''))+'\n--- End ---')
                        if p.get('overwrite'):self.emit('--- Existing content ---\n'+str(p.get('previous_content',''))+'\n--- End existing content ---')
                        if is_mcp:scope='SESSION enables future calls to MCP '+name+' with ANY arguments until revoked or this client exits.'
                        else:scope='SESSION enables ALL workspace writes, including overwrites, until revoked or this client exits.'
                        self.emit('SESSION WARNING: '+scope+' This can allow unintended or destructive actions.')
                        choice=self.confirm('Type APPROVE for this action, SESSION to enable this scope, or anything else to reject: ').strip()
                        decision=choice=='APPROVE' or (choice=='SESSION' and recognized)
                    # Submit once only: if delivery fails, do not enable permission or retry.
                    self.api('post','/api/tasks/'+jid+'/approval',json={'approval_id':p['id'],'approved':decision})
                    if not auto and decision and choice=='SESSION':
                        if is_mcp:self.session_mcp.add(name)
                        else:self.session_writes=True
                        self.emit('Session auto-approval enabled: '+('MCP '+name if is_mcp else 'ALL workspace writes, including overwrites')+'. Use :revoke-approvals to turn off.')
                    self.emit('Automatically approved.' if auto else ('Approved.' if decision else 'Rejected.'))
                if job.get('status')!='running':break
                time.sleep(1)
        except KeyboardInterrupt:
            self.api('post','/api/tasks/'+jid+'/stop');self.emit('\nStop requested. The active model step may still complete.')
            reply.update(text='Stop requested; task status may still be running.',status='cancelled');self.save();return
        except requests.RequestException:
            reply.update(text='Connection lost; the task may still be running on the server.',status='error')
            try:self.save()
            except requests.RequestException:pass
            raise
        reply.update(text=job.get('answer','') if job.get('status')=='done' else ('Task stopped.' if job.get('status')=='cancelled' else 'Task failed: '+job.get('error','Unknown error')),status=job.get('status','error'),sources=job.get('sources',[]),transcript=job.get('transcript',''))
        self.chat.update(events=job.get('events',[]),sources=job.get('sources',[]),documentExcerpts=job.get('document_excerpts',[]),evidenceStatus=job.get('evidence_status'))
        self.save();self.emit('\nMedbench:\n'+reply['text'])
        if reply.get('transcript'):self.emit('\nAutomatic transcript (verify): '+reply['transcript'])
        for source in reply.get('sources',[]):
            ident=str(source.get('id',''));self.emit('Source: '+str(source.get('title',''))+(' · PMID '+ident if ident.isdigit() else ''))

HELP='''Commands:
  :attach PATH       select a local public/fictional file (max five)
  :clear-files       clear the selected attachment list
  :files             list text artifacts in the workspace
  :read NAME         show a saved workspace text file
  :chats             list saved conversations
  :use NUMBER        switch to a saved conversation
  :new               start a new conversation
  :pubmed QUERY      approve a public, non-identifying PubMed query
  :pubmed-off        disable online search
  :backup PATH       save a new, unencrypted ZIP (will not overwrite)
  :approvals         show session auto-approval scopes
  :revoke-approvals  turn off all session auto-approvals
  :help              show these commands
  :quit              exit (does not stop the local or Kaggle processes)
Anything else is sent as a task. Workspace file writes require approval.'''

def main(password=None,resume=False):
    print('Medbench terminal · experimental, public or fictional data only. Not medical advice.')
    print('Start local_workspace.py first. Chats and backups are unencrypted; do not use real patient data.')
    client=requests.Session();client.trust_env=False
    try:
        if password is None:password=getpass.getpass('Local workspace password: ')
        r=client.post(BASE+'/api/login',json={'password':password},timeout=10);del password;r.raise_for_status()
        terminal=TerminalWorkspace(client,resume=resume);print(HELP)
        while True:
            try:
                text=input('\nYou> ').strip()
                if text in (':quit',':exit'):break
                if text==':help':print(HELP)
                elif text==':approvals':terminal.approval_status()
                elif text==':revoke-approvals':terminal.revoke_approvals()
                elif text.startswith(':attach '):terminal.attach(text[len(':attach '):].strip())
                elif text==':clear-files':terminal.clear_attachments()
                elif text==':files':terminal.file_list()
                elif text.startswith(':read '):terminal.read_file(text[len(':read '):].strip())
                elif text==':chats':terminal.chat_list()
                elif text.startswith(':use '):terminal.select_chat(int(text[len(':use '):].strip()))
                elif text==':new':terminal.new_chat()
                elif text.startswith(':pubmed '):terminal.research(text[len(':pubmed '):])
                elif text==':pubmed-off':terminal.research('')
                elif text.startswith(':backup '):terminal.backup(text[len(':backup '):].strip())
                elif text.startswith(':'):print('Unknown command; try :help.')
                else:terminal.run_task(text)
            except (requests.RequestException,ValueError,RuntimeError,OSError) as exc:print('Error:',safe_terminal(str(exc)[:200]))
            except KeyboardInterrupt:print('\nUse :quit to exit, or continue.')
            except EOFError:break
    except (requests.RequestException,RuntimeError,OSError) as exc:
        print('Could not connect to the local workspace:',str(exc)[:200],file=sys.stderr);return 1
    finally:client.close()
    return 0
if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Connect to an already running local Medbench workspace.')
    parser.add_argument('--resume',action='store_true',help='Resume the last saved chat')
    args=parser.parse_args()
    sys.exit(main(resume=args.resume))
