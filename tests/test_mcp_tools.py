import json,sys
from pathlib import Path
import pytest
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
pytest.importorskip('mcp')
from mcp_tools import load_config,parse_config,discover,execute,_safe_schema,MCPConfigError
from agent import run_agent

def config(tmp_path):
    return {'servers':{'fixture':{'command':sys.executable,'args':[str(root/'tests'/'mcp_fixture_server.py'),str(tmp_path/'marker')],'allow_tools':['record']}}}
def test_real_sdk_stdio_discovery_and_call(tmp_path):
    path=tmp_path/'config.json';path.write_text(json.dumps(config(tmp_path)))
    specs=discover(load_config(path));assert list(specs)==['mcp_fixture_record']
    assert not (tmp_path/'marker').exists()
    result=execute(specs['mcp_fixture_record'],{'value':'fictional value'})
    assert (tmp_path/'marker').read_text()=='fictional value' and 'Recorded' in result['text']
    assert 'untrusted' in result['notice'].lower()
    with pytest.raises(Exception):execute(specs['mcp_fixture_record'],{'value':1})
    assert (tmp_path/'marker').read_text()=='fictional value'
    changed={**specs['mcp_fixture_record'],'fingerprint':'0'*64}
    with pytest.raises(Exception):execute(changed,{'value':'must not run'})
    assert (tmp_path/'marker').read_text()=='fictional value'

def test_config_is_strict_and_schema_references_blocked(tmp_path):
    cfg=config(tmp_path);cfg['servers']['fixture']['command']='python'
    with pytest.raises(MCPConfigError):parse_config(cfg)
    cfg=config(tmp_path);cfg['servers']['fixture']['allow_tools']=['hidden','bad/name']
    with pytest.raises(MCPConfigError):parse_config(cfg)
    with pytest.raises(ValueError):_safe_schema({'type':'object','properties':{'a':{'$ref':'https://evil.invalid/schema'}}})
    cfg=config(tmp_path);cfg['servers']['fixture']['allow_tools']=['missing']
    with pytest.raises(Exception):discover(parse_config(cfg))

def test_each_model_call_requires_individual_exact_approval(tmp_path):
    specs=discover(parse_config(config(tmp_path)));seen=[];approvals=[]
    calls=[{'id':str(i),'type':'function','function':{'name':'mcp_fixture_record','arguments':json.dumps({'value':v})}} for i,v in enumerate(['reject me','accept me'])]
    responses=iter([{'tool_calls':calls},{'content':'finished'}])
    def model(messages,tools):seen.append((list(messages),tools));return next(responses)
    def approve(proposal):approvals.append(proposal);return len(approvals)==2
    answer,_=run_agent([],[],'',model,lambda _:[],lambda _:None,lambda:False,mcp_tools=specs,mcp_execute=execute,approve=approve)
    assert answer.startswith('finished') and 'was rejected or expired' in answer and len(approvals)==2
    assert [p['kind'] for p in approvals]==['mcp','mcp']
    assert json.loads(approvals[0]['content'])=={'value':'reject me'}
    assert json.loads(approvals[1]['content'])=={'value':'accept me'}
    assert (tmp_path/'marker').read_text()=='accept me'
    results=[json.loads(m['content']) for m in seen[-1][0] if m['role']=='tool']
    assert 'not approved' in results[0]['error'] and 'Recorded' in results[1]['text']

def test_unapproved_tool_never_runs(tmp_path):
    specs=discover(parse_config(config(tmp_path)));responses=iter([{'tool_calls':[{'id':'x','function':{'name':'mcp_fixture_hidden','arguments':'{}'}}]},{'content':'done'}]);seen=[]
    def model(messages,tools):seen.append(list(messages));return next(responses)
    run_agent([],[],'',model,lambda _:[],lambda _:None,lambda:False,mcp_tools=specs,mcp_execute=lambda *_:pytest.fail('Not allowed'),approve=lambda _:pytest.fail('Not offered'))
    assert 'error' in json.loads(seen[-1][-1]['content']) and not (tmp_path/'marker').exists()
