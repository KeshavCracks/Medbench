import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
from agent import run_agent,AgentCancelled,MAX_CALLS

def call(name,args='{}',id='call1'):
    return {'id':id,'type':'function','function':{'name':name,'arguments':args}}

def test_agent_executes_selected_document_and_approved_query():
    doc={'id':'selected','kind':'document','name':'sample.txt','text':'[File sample.txt] 42 subjects', 'notice':''}
    results=iter([{'content':None,'tool_calls':[call('read_document','{"file_id":"selected"}','call2'),call('search_pubmed','{"query":"rewritten query"}','call3')]},
                  {'content':'A research draft based on supplied sources.'}])
    seen=[];queries=[];events=[]
    def model(messages,tools):seen.append((list(messages),tools));return next(results)
    def search(q):queries.append(q);return [{'id':'123','title':'Study','abstract':'a'*1000}]
    result,sources=run_agent([{'role':'user','content':'test'}],[doc],'public query',model,search,events.append,lambda:False)
    assert result.startswith('A research draft') and queries==['public query'] and sources[0]['id']=='123'
    last_tools=[x for x in seen[-1][0] if x['role']=='tool']
    assert any('42 subjects' in x['content'] for x in last_tools)
    assert any('Agent searched PubMed' in e for e in events)
    assert len(json.loads(last_tools[-1]['content'])['sources'][0]['abstract'])==900

def test_search_never_accepts_model_query_or_unapproved_tool():
    calls=[call('search_pubmed','{"query":"private secret"}','a'),call('read_document','{"file_id":"private"}','b'),call('execute','{"command":"anything"}','c')]
    responses=iter([{'tool_calls':calls},{'content':'No tools executed.'}]);sent=[];queries=[]
    def model(messages,tools):sent.append(list(messages));return next(responses)
    answer,sources=run_agent([{'role':'user','content':'test'}],[], 'approved only',model,lambda q:(queries.append(q) or []),lambda e:None,lambda:False)
    assert answer=='No tools executed.' and sources==[] and queries==['approved only']
    results=[json.loads(m['content']) for m in sent[-1] if m['role']=='tool']
    assert sum('error' in result for result in results)==2

def test_no_search_offered_without_opt_in_and_document_cannot_escape_selection():
    seen=[];responses=iter([{'tool_calls':[call('read_document','{"file_id":"other"}') ]},{'content':'done'}])
    doc={'id':'allowed','name':'doc','text':'private'}
    def model(messages,tools):seen.append((list(messages),tools));return next(responses)
    answer,_=run_agent([], [doc], '',model,lambda q:pytest.fail('Search must not run'),lambda x:None,lambda:False)
    assert answer=='done' and 'search_pubmed' not in [x['function']['name'] for x in seen[0][1]]
    assert json.loads(seen[-1][0][-1]['content']).get('error')

def test_cancellation_and_tool_limit():
    with pytest.raises(AgentCancelled):run_agent([],[], '',lambda *a:pytest.fail('No model call'),lambda x:None,lambda x:None,lambda:True)
    with pytest.raises(ValueError,match='limit'):
        run_agent([],[], 'q',lambda *a:{'tool_calls':[call('search_pubmed',id=str(i)) for i in range(MAX_CALLS+1)]},lambda x:[],lambda x:None,lambda:False)

def test_repeat_search_is_cached_and_docs_are_bounded():
    doc={'id':'d','name':'long','text':'x'*7000}
    responses=iter([{'tool_calls':[call('search_pubmed','{"query":"x"}',id='a'),call('search_pubmed','{"query":"different"}',id='b'),call('read_document','{"file_id":"d"}','c')]},{'content':'done'}]);calls=[];seen=[]
    def model(messages,tools):seen.append(list(messages));return next(responses)
    run_agent([], [doc], 'q',model,lambda q:(calls.append(q) or []),lambda e:None,lambda:False)
    assert calls==['q']
    result=json.loads(seen[-1][-1]['content']);assert result['truncated'] and len(result['text'])==4000

def test_document_offsets_and_usage_are_bounded():
    doc={'id':'d','name':'long.txt','text':'a'*4000+'TAIL'}
    responses=iter([{'tool_calls':[call('read_document','{"file_id":"d","offset":4000}') ]},{'content':'done'}]);seen=[];usage={}
    def model(messages,tools):seen.append(list(messages));return next(responses)
    run_agent([], [doc], '',model,lambda q:[],lambda e:None,lambda:False,usage=usage)
    tool=json.loads(seen[-1][-1]['content'])
    assert tool['text']=='TAIL' and tool['offset']==4000 and tool['next_offset'] is None
    assert usage['read_documents']=={'d'} and usage['partial_documents']=={'d'}

@pytest.mark.parametrize('offset',[-1,True,99999,'1'])
def test_invalid_offsets_are_rejected(offset):
    doc={'id':'d','name':'sample','text':'abc'}
    responses=iter([{'tool_calls':[call('read_document',json.dumps({'file_id':'d','offset':offset}))]},{'content':'done'}]);seen=[];usage={}
    def model(messages,tools):seen.append(list(messages));return next(responses)
    run_agent([], [doc], '',model,lambda q:[],lambda e:None,lambda:False,usage=usage)
    assert 'error' in json.loads(seen[-1][-1]['content']) and not usage['read_documents']

def test_document_evidence_exact_excerpt_tracks_tool_output():
    doc={'id':'chosen','name':'research.txt','text':'known beginning and ending'};usage={};responses=iter([{'tool_calls':[call('read_document','{"file_id":"chosen","offset":6}')]},{'content':'ok'}])
    answer,_=run_agent([], [doc],'',lambda *a:next(responses),lambda q:[],lambda e:None,lambda:False,usage)
    x=usage['document_excerpts'][0]
    assert answer=='ok' and x['name']=='research.txt' and x['text']=='beginning and ending' and x['offset']==6

def test_full_coverage_is_recognized_only_for_contiguous_chunks():
    doc={'id':'d','name':'long.txt','text':'a'*3200}
    responses=iter([{'tool_calls':[call('read_document','{"file_id":"d","offset":0}','a')]},
                    {'tool_calls':[call('read_document','{"file_id":"d","offset":1600}','b')]},
                    {'content':'done'}]);usage={}
    run_agent([], [doc], '',lambda *a:next(responses),lambda q:[],lambda e:None,lambda:False,usage=usage,excerpt_limit=1600,document_budget=6400)
    assert usage['read_documents']=={'d'} and not usage['partial_documents']
    assert [x['offset'] for x in usage['document_excerpts']]==[0,1600]

def test_noncontiguous_reads_are_still_partial():
    doc={'id':'d','name':'long.txt','text':'a'*4800}
    responses=iter([{'tool_calls':[call('read_document','{"file_id":"d","offset":0}','a'),call('read_document','{"file_id":"d","offset":3200}','b')]},{'content':'done'}]);usage={}
    run_agent([], [doc], '',lambda *a:next(responses),lambda q:[],lambda e:None,lambda:False,usage=usage,excerpt_limit=1600,document_budget=6400)
    assert usage['partial_documents']=={'d'}

def test_small_context_pubmed_budget_is_explicit_and_tracks_shown_ids():
    sources=[{'id':str(i),'title':'Public study','abstract':'x'*1000} for i in range(5)]
    responses=iter([{'tool_calls':[call('search_pubmed','{"query":"public query"}')]},{'content':'done'}]);seen=[];usage={}
    def model(messages,tools):seen.append(list(messages));return next(responses)
    answer,retrieved=run_agent([],[],'public query',model,lambda q:sources,lambda e:None,lambda:False,usage=usage,pubmed_max_sources=3,pubmed_abstract_limit=500)
    result=json.loads(seen[-1][-1]['content'])
    assert len(retrieved)==5 and len(result['sources'])==3
    assert result['retrieved_count']==5 and result['shown_to_model']==3
    assert all(len(x['abstract'])==500 for x in result['sources'])
    assert usage['pubmed_shown_ids']==['0','1','2']
