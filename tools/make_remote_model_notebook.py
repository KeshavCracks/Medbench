"""Build opt-in experimental Kaggle remote-model notebook (not production)."""
from pathlib import Path
import nbformat
root=Path(__file__).resolve().parents[1]
src=nbformat.read(root/'MedWorkbench_Kaggle.ipynb',4)
md=nbformat.v4.new_markdown_cell;code=nbformat.v4.new_code_cell
cells=[md('''# Medbench · experimental remote model

**Public / fictional data only. Not for patient records or medical decisions.** This notebook starts MedGemma on Kaggle and, only when opted in, exposes a restricted model gateway through a Cloudflare Quick Tunnel for a locally running MedWorkbench harness. The gateway API and tunnel are internet-facing. A secret key is required but this is not production-grade security or PHI compliance.

The tunnel can fail: Kaggle staff have said tunnelling is generally blocked. Permission for this particular use is unresolved; check Kaggle's terms and stop if blocked. Do not use this to bypass provider restrictions. Cloudflare Quick Tunnels are for testing, have no SLA and do not support SSE. Network access sends prompts and model context through Cloudflare to Kaggle. Keep notebook private; never publish tunnel URLs or secrets; clear outputs before sharing. Kaggle GPU quota and availability apply.

Select GPU T4 x2 and Internet on. Run cells in order. Default model 26B Q3 took minutes per step in our previous Kaggle smoke test. Stop the session at the end.'''),src.cells[1],src.cells[2],src.cells[3],src.cells[4],
md('''## Start an opt-in experimental connection

Enter your own randomly generated URL-safe gateway key of **at least 32 characters** at the hidden prompt, then enter the same key in the local launcher. Do not put it in notebook source, logs, chat, or screenshots. The URL is not an authentication mechanism; the gateway rejects requests without the key. For a short fictional-data test only.'''),
code('''# Opt-in connection. Disabled by default; check provider terms first.
ENABLE_EXPERIMENTAL_TUNNEL = False
I_HAVE_REVIEWED_KAGGLE_TERMS = False
if ENABLE_EXPERIMENTAL_TUNNEL:
    if not I_HAVE_REVIEWED_KAGGLE_TERMS: raise RuntimeError('Review Kaggle terms and the tunnel limitation before enabling.')
    import os,sys,hashlib,subprocess,time,re,getpass,requests
    from pathlib import Path
    sys.path.insert(0, scratch+'/app')
    from model_bridge import check_token
    gateway_key=check_token(getpass.getpass('Gateway key (hidden, 32+ URL-safe characters): '))
    if any(globals().get(n) and globals()[n].poll() is None for n in ('gateway_process','tunnel_process')): raise RuntimeError('Gateway or tunnel already running.')
    binary=Path(scratch)/'cloudflared'
    url='https://github.com/cloudflare/cloudflared/releases/download/2026.11.1/cloudflared-linux-amd64'
    subprocess.run(['wget','-q','-O',str(binary),url],check=True)
    if hashlib.sha256(binary.read_bytes()).hexdigest()!='97bb3b02d23a5980fc9c15a1a270e692da1923f103f920d5b16d4931d5ab55e7': raise RuntimeError('Cloudflared checksum mismatch.')
    binary.chmod(0o700)
    e=os.environ.copy();e.update(MW_BRIDGE_MODE='gateway',MW_GATEWAY_KEY=gateway_key,MW_GATEWAY_MODEL_URL='http://127.0.0.1:9098')
    gateway_log=open(scratch+'/gateway.log','w')
    gateway_process=subprocess.Popen([sys.executable,'-m','uvicorn','model_bridge:build_from_env','--factory','--host','127.0.0.1','--port','9097','--no-access-log'],cwd=scratch+'/app',env=e,stdout=gateway_log,stderr=subprocess.STDOUT)
    del e
    sess=requests.Session();sess.trust_env=False
    try:
        for _ in range(45):
            if gateway_process.poll() is not None: raise RuntimeError('Gateway failed to start.')
            try:
                r=sess.get('http://127.0.0.1:9097/health',headers={'Authorization':'Bearer '+gateway_key},timeout=2)
                if r.status_code==200:break
            except requests.RequestException:pass
            time.sleep(1)
        else:raise RuntimeError('Gateway not ready.')
        if sess.get('http://127.0.0.1:9097/health',timeout=2).status_code!=401:raise RuntimeError('Gateway auth check failed; not opening tunnel.')
        tunnel_log=open(scratch+'/tunnel.log','w')
        tunnel_process=subprocess.Popen([str(binary),'tunnel','--url','http://127.0.0.1:9097'],stdout=tunnel_log,stderr=subprocess.STDOUT)
        endpoint=None
        for _ in range(60):
            if tunnel_process.poll() is not None:break
            match=re.search(r'https://[a-z0-9-]+\\.trycloudflare\\.com',Path(scratch+'/tunnel.log').read_text(errors='replace'))
            if match:endpoint=match.group(0);break
            time.sleep(1)
        if not endpoint:raise RuntimeError('Tunnel unavailable or blocked; stopped. Do not bypass provider restrictions.')
        print('Private connection URL for your local launcher:',endpoint)
        print('Use the gateway key you entered above. Never publish this output.')
    except Exception:
        for n in ('tunnel_process','gateway_process'):
            p=globals().get(n)
            if p and p.poll() is None: p.terminate();p.wait(timeout=5)
        raise
    finally:del gateway_key
else: print('Tunnel disabled; no public gateway was started.')
'''),
code('''# Stop tunnel, gateway and model when done. Also stop the Kaggle session.
STOP_SESSION = False
if STOP_SESSION:
    for name in ('tunnel_process','gateway_process','model_process'):
        proc=globals().get(name)
        if proc and proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=5)
            except subprocess.TimeoutExpired:proc.kill();proc.wait()
    print('Processes stopped. Stop the Kaggle session too.')
else: print('Processes may still be running.')
''')]
nb=nbformat.v4.new_notebook(cells=cells,metadata={'kernelspec':{'display_name':'Python 3','language':'python','name':'python3'},'language_info':{'name':'python'}})
nbformat.validate(nb);nbformat.write(nb,root/'MedWorkbench_Remote_Model.ipynb')
print('Created',root/'MedWorkbench_Remote_Model.ipynb')
