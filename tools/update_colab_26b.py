"""Update Colab model selector and notebook-native task form (no external tunnel)."""
import json,textwrap
from pathlib import Path
root=Path(__file__).resolve().parents[1]
p=root/'MedWorkbench_Colab.ipynb';n=json.loads(p.read_text())
def cell(i,source): n['cells'][i]['source']=textwrap.dedent(source).lstrip('\n').splitlines(keepends=True)
cell(3,'''\
# 3. Choose your model and context.
# 26B Q3 has been piloted on a free T4. This packaged integration is not yet T4-tested.
PROFILE = 'gguf-26b-q3' #@param ['gguf-26b-q3', 'gguf-e4b', 'e4b', '26b']
CONTEXT_TOKENS = 2048 #@param [2048, 4096, 8192] {type:'raw'}
QUANT_26B = '4bit' #@param ['4bit', 'none']
# 4096 and 8192 for 26B are experimental; may fail or run slowly on a T4.
import subprocess, sys, os
if CONTEXT_TOKENS not in (2048,4096,8192): raise ValueError('Invalid context')
subprocess.run([sys.executable,'-m','pip','install','-q','-r','/content/medworkbench/requirements.txt'],check=True)
packages=(['litert-lm>=0.20.1'] if PROFILE=='e4b' else ['transformers>=5.15.0','accelerate','bitsandbytes','torch'] if PROFILE=='26b' else ['huggingface_hub','faster-whisper==1.2.1','av>=14,<17'])
subprocess.run([sys.executable,'-m','pip','install','-q',*packages],check=True)
if not os.path.exists('/usr/bin/ffmpeg'):
    subprocess.run(['apt-get','-qq','update'],check=True)
    subprocess.run(['apt-get','-qq','install','-y','ffmpeg'],check=True)
print('Dependencies installed for',PROFILE,'· context',CONTEXT_TOKENS)
''')
cell(4,'''\
# 3b. Start the selected GGUF model on this Colab GPU (no tunnel).
# 26B Q3 downloads about 13.7 GB; allow extra disk, RAM and startup time.
if PROFILE in ('gguf-e4b','gguf-26b-q3'):
    import os, sys, subprocess, tarfile, requests, time, hashlib
    from huggingface_hub import hf_hub_download
    gpu=subprocess.run(['nvidia-smi','--query-gpu=name,memory.total','--format=csv,noheader'],capture_output=True,text=True)
    if gpu.returncode or not gpu.stdout.strip(): raise RuntimeError('No GPU detected. Select a GPU runtime and rerun.')
    print('GPU:',gpu.stdout.strip())
    folder='/content/medworkbench-llama'; os.makedirs(folder,exist_ok=True)
    for name in ('llama-b13019-bin-ubuntu-cuda-12.8-x64.tar.gz','cudart-llama-b13019-bin-ubuntu-cuda-12.8-x64.tar.gz'):
        path=os.path.join(folder,name)
        if not os.path.exists(path): subprocess.run(['wget','-q','--show-progress','-O',path,'https://github.com/ggml-org/llama.cpp/releases/download/b13019/'+name],check=True)
        with tarfile.open(path,'r:gz') as archive: archive.extractall(folder,filter='data')
    if PROFILE=='gguf-26b-q3':
        model=('unsloth/medgemma-2-26B-A4B-it-GGUF','medgemma-2-26B-A4B-it-UD-Q3_K_XL.gguf','355d36e82e0e1758b3c956f283d9352ea75d6d15','1755c4258289c043cac4f07fb904ef487d3665b3166950ac073ddd7125cdfe1d')
        vision=('ggml-org/medgemma-2-26B-A4B-it-GGUF','mmproj-medgemma-2-26B-A4B-it-Q8_0.gguf','45b0d6b03715c0b5616e54c66ea91f3aa46830ee','251a354550621f4f24eda36fdc5dea35f9fd475f8bfde35433228d6d5fc3e592')
    else:
        model=('ggml-org/medgemma-2-E4B-it-GGUF','medgemma-2-E4B-it-Q4_K_M.gguf','d0468cf62617bbcdb51df0e5b82733c3b9d1fe19','05504e11c3876b474142ef414604e72b179eb4e826f68887b9be90b7265c470d')
        vision=('ggml-org/medgemma-2-E4B-it-GGUF','mmproj-medgemma-2-E4B-it-Q8_0.gguf','d0468cf62617bbcdb51df0e5b82733c3b9d1fe19','86798ce6d3173405129548f89a0f61f1ef136e30c5d1d54fccdfcece9b3e4f4a')
    def get_verified(spec):
        repo,name,revision,expected=spec
        path=hf_hub_download(repo,name,revision=revision,local_dir='/content/medworkbench-model',token=False)
        digest=hashlib.sha256()
        with open(path,'rb') as f:
            for block in iter(lambda:f.read(8*1024*1024),b''): digest.update(block)
        if digest.hexdigest()!=expected: raise RuntimeError('Unexpected checksum for '+name)
        print('Verified:',name)
        return path
    model_path=get_verified(model); projector_path=get_verified(vision)
    if 'model_process' in globals() and model_process.poll() is None: raise RuntimeError('Model already running; stop session before changing profiles.')
    model_env=os.environ.copy();model_env['LD_LIBRARY_PATH']=folder+'/cudart-llama-b13019-bin-ubuntu-cuda-12.8-x64:'+model_env.get('LD_LIBRARY_PATH','')
    model_log=open('/content/medworkbench-model.log','w')
    command=[folder+'/llama-b13019/llama-server','-m',model_path,'--mmproj',projector_path,'--host','127.0.0.1','--port','9098','-ngl','99','-c',str(CONTEXT_TOKENS),'-np','1','--jinja','--reasoning','off']
    if PROFILE=='gguf-26b-q3': command += ['--fit','off','-b','512','-ub','512','-fa','off','-t','2','--no-warmup','--cache-ram','0']
    model_process=subprocess.Popen(command,env=model_env,stdout=model_log,stderr=subprocess.STDOUT)
    local=requests.Session();local.trust_env=False
    for _ in range(600):
        if model_process.poll() is not None: raise RuntimeError('Model stopped. Check /content/medworkbench-model.log; try 2048 context or E4B.')
        try:
            if local.get('http://127.0.0.1:9098/health',timeout=2).ok: break
        except requests.RequestException: pass
        time.sleep(1)
    else: raise RuntimeError('Startup exceeded 10 minutes; inspect /content/medworkbench-model.log.')
    print('Model server ready. First prompt can be slow; inspect GPU and log if needed.')
else:
    print('GGUF setup skipped.')
''')
cell(5,'''\
# 4. Start the notebook workspace. Only gated legacy profiles need a Hugging Face token.
import getpass, os, subprocess, time, requests
hf_token=getpass.getpass('Hugging Face read token: ') if PROFILE in ('e4b','26b') else ''
password=getpass.getpass('Create a strong temporary workspace password (at least 16 characters): ')
if len(password)<16: raise ValueError('Use at least 16 characters.')
if 'server_process' in globals() and server_process.poll() is None: raise RuntimeError('Server already running. Stop it before starting again.')
env=os.environ.copy();env.update({'HF_TOKEN':hf_token,'MW_PASSWORD':password,'MW_PROFILE':PROFILE,'MW_26_QUANT':QUANT_26B,'MW_CONTEXT_TOKENS':str(CONTEXT_TOKENS)})
log=open('/content/medworkbench.log','w')
server_process=subprocess.Popen([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','8081'],cwd='/content/medworkbench',env=env,stdout=log,stderr=subprocess.STDOUT)
del env,password,hf_token
local=requests.Session();local.trust_env=False
for i in range(60):
    if server_process.poll() is not None: raise RuntimeError('Server exited. Inspect /content/medworkbench.log')
    try:
        if local.get('http://127.0.0.1:8081/health',timeout=2).ok: break
    except requests.RequestException: pass
    time.sleep(1)
else: raise RuntimeError('Server not reachable. Inspect /content/medworkbench.log')
print('Workspace started. Model status and results appear in the next notebook cell.')
''')
cell(6,'''\
## Notebook workspace — recommended for free Colab

Use the next cell as the interface: type a request, optionally upload fictional/public files, and optionally opt in to an exact **public, non-identifying** PubMed query. Run it again for another task. Inputs and outputs are inside Colab; the model runs on Colab's GPU, not your computer. No tunnel is needed. This form is newly built and has not yet been tested in an actual Colab browser.

**Synthetic/public data only.** If you share a notebook, saved outputs may be visible to others; turn off saved outputs or clear them. If PubMed is enabled the exact query is sent to NCBI. Generated drafts and citations can be incorrect.
''')
cell(7,'''\
# 5. Notebook-native research task — run again for another task.
RUN_NOTEBOOK_TASK = True #@param {type:'boolean'}
REQUEST = 'Summarize the attached fictional research document and quote its evidence.' #@param {type:'string'}
UPLOAD_ATTACHMENTS = False #@param {type:'boolean'}
SEARCH_PUBMED = False #@param {type:'boolean'}
PUBLIC_PUBMED_QUERY = '' #@param {type:'string'}
CONTINUE_CONVERSATION = False #@param {type:'boolean'}
if RUN_NOTEBOOK_TASK:
    import requests, getpass, time, io
    if not REQUEST.strip(): raise ValueError('Enter a research request.')
    if SEARCH_PUBMED and not PUBLIC_PUBMED_QUERY.strip(): raise ValueError('Enter an explicitly approved public, non-identifying query.')
    client=requests.Session();client.trust_env=False
    secret=getpass.getpass('Workspace password: ')
    try: login=client.post('http://127.0.0.1:8081/api/login',json={'password':secret},timeout=10)
    finally: del secret
    login.raise_for_status();headers={'X-Workbench-Request':'1'}
    for _ in range(600):
        status=client.get('http://127.0.0.1:8081/api/status',timeout=10).json()
        if status['status']=='ready': break
        if status['status']=='error': raise RuntimeError(status['detail'])
        time.sleep(1)
    else: raise RuntimeError('Model is not ready; see /content/medworkbench.log')
    print('Model:',status['profile'],'· context:',status.get('context_tokens'),'tokens')
    selected=[]
    if UPLOAD_ATTACHMENTS:
        from google.colab import files
        chosen=files.upload()
        if len(chosen)>5: raise ValueError('Choose at most five files.')
        for name,body in chosen.items():
            response=client.post('http://127.0.0.1:8081/api/upload',headers=headers,files={'file':(name,io.BytesIO(body))},timeout=90)
            response.raise_for_status();uploaded=response.json();selected.append(uploaded['id'])
            print('Attached:',uploaded['name'],uploaded.get('notice',''))
    if SEARCH_PUBMED: print('Sending approved public query to PubMed:',PUBLIC_PUBMED_QUERY)
    if 'NOTEBOOK_HISTORY' not in globals(): NOTEBOOK_HISTORY=[]
    body={'message':REQUEST,'file_ids':selected,'research':SEARCH_PUBMED,'search_query':PUBLIC_PUBMED_QUERY if SEARCH_PUBMED else '', 'history':NOTEBOOK_HISTORY[-4:] if CONTINUE_CONVERSATION else []}
    response=client.post('http://127.0.0.1:8081/api/tasks',json=body,headers=headers,timeout=15);response.raise_for_status();task_id=response.json()['id']
    seen=0; deadline=time.monotonic()+900
    while time.monotonic()<deadline:
        response=client.get('http://127.0.0.1:8081/api/tasks/'+task_id,timeout=15);response.raise_for_status();result=response.json()
        for ev in result.get('events',[])[seen:]: print(' •',ev.get('text',''))
        seen=len(result.get('events',[]))
        if result['status']!='running': break
        time.sleep(2)
    else:
        client.post('http://127.0.0.1:8081/api/tasks/'+task_id+'/stop',headers=headers,timeout=10)
        raise TimeoutError('Task timed out; requested stop after current operation.')
    if result['status']!='done': raise RuntimeError(result.get('error') or result['status'])
    print('\\nRESEARCH DRAFT — VERIFY INDEPENDENTLY\\n')
    print(result['answer'])
    if result.get('transcript'): print('\\nTRANSCRIPT — VERIFY AGAINST AUDIO\\n',result['transcript'])
    for source in result.get('sources',[]): print('\\nSOURCE:',source.get('title',''),source.get('url',''))
    for excerpt in result.get('document_excerpts',[]):
        print('\\nDOCUMENT EXCERPT:',excerpt.get('name',''),'offset',excerpt.get('offset',0),'\\n',excerpt.get('text',''))
    print('\\nEvidence status:',result.get('evidence_status',{}))
    NOTEBOOK_HISTORY.extend([{'role':'user','content':REQUEST},{'role':'assistant','content':result['answer']}]);NOTEBOOK_HISTORY=NOTEBOOK_HISTORY[-4:]
else:
    print('Task skipped. Check RUN_NOTEBOOK_TASK and run the cell to use the workspace.')
''')
cell(8,'''\
## Optional web interface — not for free Colab's restricted use

Free managed Colab runtimes without a positive compute-unit balance prohibit bypassing the notebook UI to interact primarily through a web UI. The optional public tunnel below is for an environment and use that permit it; this notebook does not claim that merely having a paid plan automatically permits every tunnel or service. [Google's FAQ](https://research.google.com/colaboratory/faq.html) describes the restrictions. Use only synthetic/public data. A temporary tunnel URL is public and the prototype password is not production security.
''')
# Keep optional tunnel off by default; preserve stop cell.
p.write_text(json.dumps(n,indent=1,ensure_ascii=False)+'\n')
print('Updated model selection and notebook workspace')
