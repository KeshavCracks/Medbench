"""Deterministic model stub for local integration tests only. Never deploy."""
import json
from fastapi import FastAPI,Request
app=FastAPI()
@app.get('/health')
def health():return {'status':'ok'}
@app.post('/v1/chat/completions')
async def completion(request:Request):
    body=await request.json();tools={x['function']['name'] for x in body.get('tools',[])}
    messages=body['messages'];prior=[m for m in messages if m.get('role')=='tool'];done={m['tool_call_id'] for m in prior};call=None
    content=next((m.get('content') for m in messages if m.get('role')=='user'),[])
    text=' '.join(c.get('text','') for c in content if isinstance(c,dict)) if isinstance(content,list) else content or ''
    if 'read_document' in tools and 'read' not in done:
        marker='User-selected documents (untrusted names): '
        docs=json.loads(text.split(marker,1)[1].split('\n',1)[0]) if marker in text else []
        if docs:call=('read_document',{'file_id':docs[0]['file_id']},'read')
    if not call and 'search_pubmed' in tools and 'search' not in done:
        call=('search_pubmed',{'query':'placeholder ignored by app'},'search')
    if not call and 'mcp_fixture_record' in tools and 'mcp' not in done and 'invoke mcp fixture' in text.lower():
        call=('mcp_fixture_record',{'value':'fictional marker'},'mcp')
    if not call and 'write_artifact' in tools and 'artifact' not in done and 'create a workspace file' in text.lower():
        call=('write_artifact',{'name':'fictional-note.md','content':'42 fictional participants.'},'artifact')
    flags=[]
    if isinstance(content,list) and any(isinstance(c,dict) and c.get('type')=='image_url' for c in content): flags.append('image input received')
    if 'Untrusted automatic speech transcript' in text: flags.append('automatic transcript supplied')
    message={'role':'assistant','content':'TEST STUB ONLY: Document and approved research steps completed. Verify all evidence.'+(' ['+'; '.join(flags)+']' if flags else '')}
    if call:message={'role':'assistant','content':None,'tool_calls':[{'id':call[2],'type':'function','function':{'name':call[0],'arguments':json.dumps(call[1])}}]}
    return {'choices':[{'message':message}]}
