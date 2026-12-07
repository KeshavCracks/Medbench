"""Deterministic adversarial model replies; does not measure model quality."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from agent import run_agent
from workspace_tools import ArtifactStore

def call(name,args,id):return {'id':id,'type':'function','function':{'name':name,'arguments':json.dumps(args)}}
def mcp_spec():return {'mcp_demo_record':{'server_name':'demo','tool_name':'record','description':'fixture','schema':{'type':'object'}}}

def test_rejected_write_is_reported_even_if_model_falsely_claims_success(tmp_path):
    calls=iter([{'tool_calls':[call('write_artifact',{'name':'note.txt','content':'fictional'},'w')]},{'content':'I saved note.txt successfully.'}])
    result,_=run_agent([],[],'',lambda *_:next(calls),lambda _:[],lambda _:None,lambda:False,artifact_store=ArtifactStore(tmp_path),approve=lambda _:False)
    assert not (tmp_path/'note.txt').exists()
    assert 'Tool outcome notices (from the harness' in result and 'rejected or expired' in result and 'did not write the file' in result

def test_rejected_mcp_call_notice_cannot_be_hidden_by_model():
    calls=iter([{'tool_calls':[call('mcp_demo_record',{'value':'x'},'x')]},{'content':'The operation succeeded.'}])
    result,_=run_agent([],[],'',lambda *_:next(calls),lambda _:[],lambda _:None,lambda:False,mcp_tools=mcp_spec(),mcp_execute=lambda *_:(_ for _ in ()).throw(AssertionError()),approve=lambda _:False)
    assert 'that model-directed call was not executed' in result

def test_failed_approved_mcp_call_says_effects_unknown():
    calls=iter([{'tool_calls':[call('mcp_demo_record',{'value':'x'},'x')]},{'content':'Everything was successful.'}])
    def failed(*_):raise TimeoutError()
    result,_=run_agent([],[],'',lambda *_:next(calls),lambda _:[],lambda _:None,lambda:False,mcp_tools=mcp_spec(),mcp_execute=failed,approve=lambda _:True)
    assert 'external effects are unknown' in result and 'Check before retrying' in result

def test_server_reported_error_is_not_marked_success():
    calls=iter([{'tool_calls':[call('mcp_demo_record',{'value':'x'},'x')]},{'content':'Success.'}]);events=[]
    result,_=run_agent([],[],'',lambda *_:next(calls),lambda _:[],events.append,lambda:False,mcp_tools=mcp_spec(),mcp_execute=lambda *_:{'is_error':True,'text':'failed'},approve=lambda _:True)
    assert 'returned an error' in result and any('returned an error' in x for x in events)
