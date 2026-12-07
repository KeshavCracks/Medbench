import json, os, sys, threading, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
from workspace_tools import ArtifactStore
from agent import run_agent

def call(name,args,id):return {'id':id,'type':'function','function':{'name':name,'arguments':json.dumps(args)}}

def test_approved_multistep_agent_creates_and_reads_artifact(tmp_path):
    store=ArtifactStore(tmp_path);seen=[];approvals=[]
    replies=iter([{'tool_calls':[call('write_artifact',{'name':'report.md','content':'42 fictional participants.'},'write')]}, {'tool_calls':[call('read_artifact',{'name':'report.md'},'read')]}, {'content':'Saved the fictional report.'}])
    def model(messages,tools):seen.append(list(messages));return next(replies)
    answer,_=run_agent([],[],'',model,lambda q:[],lambda e:None,lambda:False,artifact_store=store,approve=lambda x:(approvals.append(x) or True))
    assert answer=='Saved the fictional report.' and store.read('report.md')=='42 fictional participants.'
    assert approvals[0]['name']=='report.md' and not approvals[0]['overwrite']
    assert any('42 fictional participants' in (x.get('content') or '') for x in seen[-1])

def test_reject_and_path_traversal(tmp_path):
    store=ArtifactStore(tmp_path)
    assert store.write('note.txt','test',lambda p:False)['status']=='rejected'
    assert not store.list()
    for x in ['../secret.txt','/tmp/secret.txt','x/secret.txt','.env','abc..txt','file.py','report.txt\n']:
        with pytest.raises(ValueError):store.write(x,'test',lambda p:True)

def test_symlinks_and_changed_target_are_blocked(tmp_path):
    store=ArtifactStore(tmp_path);outside=tmp_path.parent/'outside-secret.txt';outside.write_text('secret')
    (tmp_path/'link.txt').symlink_to(outside)
    assert not store.list()
    with pytest.raises(OSError):store.read('link.txt')
    (tmp_path/'file.txt').write_text('original')
    def race(_):(tmp_path/'file.txt').write_text('changed');return True
    with pytest.raises(ValueError,match='changed'):store.write('file.txt','new',race)
    assert (tmp_path/'file.txt').read_text()=='changed'

def test_text_approval_confusion_retried_without_automatic_write(tmp_path):
    store=ArtifactStore(tmp_path);proposals=[];seen=[]
    replies=iter([{'content':'I need your approval to use the write_artifact tool. Please confirm.'},{'tool_calls':[call('write_artifact',{'name':'fictional.txt','content':'fictional'},'w')]},{'content':'The file was not approved.'}])
    def model(messages,tools):seen.append(list(messages));return next(replies)
    answer,_=run_agent([],[],'',model,lambda q:[],lambda e:None,lambda:False,artifact_store=store,approve=lambda x:(proposals.append(x) or False))
    assert answer.startswith('The file was not approved.') and 'did not write the file' in answer and proposals[0]['name']=='fictional.txt' and not store.list()
    assert any('invoke write_artifact now' in (x.get('content') or '') for x in seen[1])

def test_unresolved_text_approval_has_clear_warning(tmp_path):
    store=ArtifactStore(tmp_path);responses=iter([{'content':'Please confirm approval for write_artifact.'},{'content':'Please confirm approval for write_artifact.'}])
    answer,_=run_agent([],[],'',lambda *args:next(responses),lambda q:[],lambda e:None,lambda:False,artifact_store=store,approve=lambda _:pytest.fail('Should not request'))
    assert 'No file approval was submitted' in answer and not store.list()
