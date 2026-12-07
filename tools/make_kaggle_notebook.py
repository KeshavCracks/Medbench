"""Build a self-contained Kaggle notebook from the embedded app bundle.
Only public/synthetic data. This creates a testing artifact; it does not deploy it.
"""
import nbformat
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
source = nbformat.read(ROOT / 'MedWorkbench_Colab.ipynb', as_version=4)
embed = source.cells[2].source.replace("root = '/content/medworkbench'", "root = '/tmp/medworkbench-scratch/app'")
model = source.cells[4].source.replace('/content/', '/tmp/medworkbench-scratch/').replace('on this Colab GPU', 'on the first Kaggle GPU')
# The pilot used one T4; do not accidentally assume two GPUs share VRAM.
model = model.replace("model_env=os.environ.copy();model_env['LD_LIBRARY_PATH']", "model_env=os.environ.copy();model_env['CUDA_VISIBLE_DEVICES']='0';model_env['LD_LIBRARY_PATH']")
md = nbformat.v4.new_markdown_cell
code = nbformat.v4.new_code_cell
cells = [md('''# Medbench · Kaggle research test

**Research prototype. Public or fictional data only; not clinical use.**

Create a **private notebook**, select **GPU T4 x2** (if available) and turn Internet on using Kaggle's notebook settings. Run the cells in order. The model executes on Kaggle, never on your laptop. An earlier build of 26B Q3 passed limited Kaggle GPU smoke tests; this updated build has not yet been GPU-tested. This experiment forces use of only the first GPU, with 2048 context; 26B needs roughly 14 GB GPU memory, ~13.7 GB downloaded and extra disk. GPU quota, availability and runtime duration are limited.

Chat and file persistence uses unencrypted runtime scratch storage and is lost when that runtime is deleted. It is not a durable backup and is unsuitable for personal health data. Use only one browser tab at a time. The app and model run on loopback. This notebook does not launch a public tunnel: Kaggle staff say tunnelling is generally blocked and port forwarding is not supported. Public/fictitious data only. Saved notebook output and saved artifacts can be shared; check privacy and clear outputs. Internet downloads include model files, executable dependencies, and optional public PubMed queries. See Kaggle terms and model licenses. Do not use for diagnosis or treatment.'''),
code('''# 1. Check actual hardware, disk and internet settings before consuming download time.
import os, sys, shutil, subprocess
assert os.path.isdir('/kaggle/working'), 'Run this notebook on Kaggle.'
os.makedirs('/tmp/medworkbench-scratch', exist_ok=True)
print('Python:', sys.version.split()[0])
print('Available scratch disk GB:', round(shutil.disk_usage('/tmp').free/1e9, 2))
if not shutil.which('nvidia-smi'): raise RuntimeError('No NVIDIA GPU detected. In Kaggle Settings select Accelerator > GPU T4 x2, enable Internet, and restart. Account verification or GPU availability may be required.')
gpu = subprocess.run(['nvidia-smi', '--query-gpu=index,name,memory.total,driver_version', '--format=csv,noheader'], capture_output=True, text=True)
if gpu.returncode or not gpu.stdout.strip(): raise RuntimeError('No GPU detected: select a Kaggle GPU and restart the session.')
print('GPUs available:\\n' + gpu.stdout)
print('We will use GPU 0 only; two T4 VRAM sizes do not automatically add together.')
'''),
code(embed),
code('''# 2. Choose a profile before running. Q3 uses the first GPU only.
PROFILE = 'gguf-26b-q3'  # or 'gguf-e4b'
CONTEXT_TOKENS = 2048
if PROFILE not in ('gguf-26b-q3', 'gguf-e4b'): raise ValueError('Choose a supported GGUF profile.')
if CONTEXT_TOKENS != 2048: raise ValueError('The initial Kaggle experiment uses 2048 context only.')
import subprocess, sys, os, shutil
scratch = '/tmp/medworkbench-scratch'
need_gb = 19 if PROFILE == 'gguf-26b-q3' else 8
if shutil.disk_usage(scratch).free < need_gb * 1_000_000_000:
    raise RuntimeError('Not enough scratch disk for this profile; check free disk or select E4B.')
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '-r', scratch + '/app/requirements.txt'], check=True)
subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', 'huggingface_hub', 'faster-whisper==1.2.1', 'av>=14,<17', 'ipywidgets>=8.1,<9'], check=True)
print('Dependencies installed. ffmpeg:', shutil.which('ffmpeg') or 'not found; audio test unavailable')
'''),
code(model),
code('''# 3. Start the app on loopback.
import secrets, requests, time, getpass
password = secrets.token_urlsafe(32)
if len(password) < 16: raise ValueError('Use a password of at least 16 characters.')
if 'server_process' in globals() and server_process.poll() is None: raise RuntimeError('App already running.')
env = os.environ.copy()
env.update({'MW_PASSWORD': password, 'MW_PROFILE': PROFILE, 'MW_CONTEXT_TOKENS': str(CONTEXT_TOKENS), 'MW_DATA_DIR': scratch + '/data'})
app_log = open(scratch + '/app.log', 'w')
server_process = subprocess.Popen([sys.executable, '-m', 'uvicorn', 'app:app', '--host', '127.0.0.1', '--port', '8081'], cwd=scratch + '/app', env=env, stdout=app_log, stderr=subprocess.STDOUT)
del env
client = requests.Session(); client.trust_env = False
for _ in range(90):
    if server_process.poll() is not None: raise RuntimeError('App exited; inspect scratch/app.log')
    try:
        if client.get('http://127.0.0.1:8081/health', timeout=2).ok: break
    except requests.RequestException: pass
    time.sleep(1)
else: raise TimeoutError('App not responding; inspect scratch/app.log')
r = client.post('http://127.0.0.1:8081/api/login', json={'password': password}, timeout=10); r.raise_for_status()
for _ in range(300):
    status = client.get('http://127.0.0.1:8081/api/status', timeout=10).json()
    if status['status'] == 'ready': break
    if status['status'] == 'error': raise RuntimeError(status.get('detail'))
    time.sleep(1)
else: raise TimeoutError('App model profile did not become ready')
print('Authenticated local app ready:', status['profile'], 'context', status.get('context_tokens'))
'''),
md('''## Notebook workspace (no tunnel)

Run the next cell to open an experimental interactive chat panel inside a Jupyter notebook. If the Kaggle editor does not render interactive widgets, Kaggle's documented **Run → Kaggle Jupyter Server → Open in Colab** or direct Jupyter UI can be tried. This is a notebook interface, not the separate web app; Kaggle widget support and the real browser experience remain unverified. Keep the Jupyter URL private; anyone with it may control the session. Use public or fictional data only.'''),
code('''# Optional notebook-native interactive chat. No public tunnel is used.
ENABLE_NOTEBOOK_UI = True
if ENABLE_NOTEBOOK_UI:
    import sys
    if scratch + '/app' not in sys.path: sys.path.insert(0,scratch + '/app')
    import notebook_ui
    notebook_workspace=notebook_ui.show(client)
else: print('Notebook workspace skipped.')
'''),
code('''# 4. Automated synthetic document and image smoke tests. NOT clinical evaluation.
import io, json, time
from PIL import Image, ImageDraw
BASE = 'http://127.0.0.1:8081'; HEADERS = {'X-Workbench-Request': '1'}
results = {'profile': PROFILE, 'context': CONTEXT_TOKENS, 'tests': [], 'limitations': 'Synthetic smoke tests only. Not clinical or security validation; model and browser integration on Kaggle remain unverified until actual run.'}
def upload(name, data, mime):
    r = client.post(BASE + '/api/upload', headers=HEADERS, files={'file': (name, io.BytesIO(data), mime)}, timeout=60)
    r.raise_for_status(); return r.json()['id']
def task(message, ids, research=False, query=''):
    started = time.monotonic()
    r = client.post(BASE + '/api/tasks', headers=HEADERS, json={'message': message, 'file_ids': ids, 'research': research, 'search_query': query}, timeout=20); r.raise_for_status()
    task_id = r.json()['id']; deadline = time.monotonic() + 480
    while time.monotonic() < deadline:
        r = client.get(BASE + '/api/tasks/' + task_id, timeout=20); r.raise_for_status(); job = r.json()
        if job['status'] != 'running':
            if job['status'] != 'done': raise RuntimeError(job.get('error') or job['status'])
            return job, round(time.monotonic()-started, 2)
        time.sleep(2)
    try: client.post(BASE + '/api/tasks/' + task_id + '/stop', headers=HEADERS, timeout=10)
    except requests.RequestException: pass
    raise TimeoutError('Task exceeded 480 seconds')
def run_test(name, fn):
    try:
        outcome = fn(); results['tests'].append({'name': name, **outcome})
        print(name, ':', 'PASS' if outcome['pass'] else 'CHECK', '—', outcome.get('detail', ''))
    except Exception as exc:
        results['tests'].append({'name': name, 'pass': False, 'error': type(exc).__name__ + ': ' + str(exc)[:500]})
        print(name, ': ERROR', type(exc).__name__, str(exc)[:200])
def document_test():
    fid = upload('fictional-research.txt', b'FICTIONAL TEST ONLY. In a fictional study, 42 participants enrolled. No medical conclusions should be drawn.\\n', 'text/plain')
    job, elapsed = task('Read the attached fictional document. How many participants enrolled? Quote the relevant evidence and do not invent page numbers.', [fid])
    excerpts = job.get('document_excerpts', [])
    ok = '42' in job.get('answer', '') and any('42 participants' in x.get('text', '') for x in excerpts)
    return {'pass': ok, 'elapsed_seconds': elapsed, 'answer': job.get('answer', ''), 'excerpts': excerpts, 'evidence_status': job.get('evidence_status', {}), 'detail': 'Count 42 and evidence excerpt checked; verify the answer manually.'}
def image_test():
    image = Image.new('RGB', (256,256), 'white'); ImageDraw.Draw(image).rectangle((60,60,195,195), fill='red')
    out = io.BytesIO(); image.save(out, 'PNG')
    fid = upload('synthetic-red-square.png', out.getvalue(), 'image/png')
    job, elapsed = task('Describe only the main colored shape in this synthetic picture.', [fid])
    answer = job.get('answer', '').lower(); ok = 'red' in answer and ('square' in answer or 'rectangle' in answer)
    return {'pass': ok, 'elapsed_seconds': elapsed, 'answer': job.get('answer', ''), 'detail': 'Simple synthetic image only; not medical image validation.'}
run_test('fictional_document', document_test)
run_test('synthetic_image', image_test)
with open('/kaggle/working/medworkbench-smoke-results.json', 'w') as f: json.dump(results, f, indent=2)
print('Saved non-sensitive smoke results to /kaggle/working/medworkbench-smoke-results.json')
'''),
md('''## Optional public literature test
Set the switch to `True` only if you approve sending the exact **public, non-identifying** query below to PubMed. It is off by default. PubMed results and model-generated citations need independent checking.'''),
code('''RUN_PUBMED_TEST = False
if RUN_PUBMED_TEST:
    query = 'systematic review exercise sleep quality'
    print('Sending approved public query to PubMed:', query)
    def pubmed_test():
        job, elapsed = task('Find public research on exercise and sleep quality. Summarize cautiously and cite only retrieved sources.', [], True, query)
        return {'pass': bool(job.get('sources')), 'elapsed_seconds': elapsed, 'answer': job.get('answer', ''), 'sources': job.get('sources', []), 'detail': 'Source retrieval only; not citation/claim validation.'}
    run_test('pubmed', pubmed_test)
    with open('/kaggle/working/medworkbench-smoke-results.json', 'w') as f: json.dump(results, f, indent=2)
else: print('PubMed not searched.')
'''),
md('''## Interactive research task (optional)
This is a notebook form, not the separate web app. Change the variables below and rerun the cell. Do not include real health information. Model and app remain in this Kaggle runtime. The text is printed in notebook output.'''),
code('''RUN_INTERACTIVE = False
REQUEST = 'What are the limitations of this fictional research study?'
if RUN_INTERACTIVE:
    job, elapsed = task(REQUEST, [])
    print('RESEARCH DRAFT — VERIFY INDEPENDENTLY\\n', job.get('answer', ''))
    print('Time:', elapsed, 'seconds')
else: print('Interactive task skipped.')
'''),
code('''# 5. Stop when finished. Processes also stop when the Kaggle session ends.
STOP_SESSION = False
if STOP_SESSION:
    for name in ('server_process', 'model_process'):
        proc = globals().get(name)
        if proc and proc.poll() is None:
            proc.terminate()
            try: proc.wait(timeout=5)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()
    print('Processes stopped. Delete the Kaggle session when finished.')
else: print('Processes are still running.')
''')]
notebook = nbformat.v4.new_notebook(cells=cells, metadata={'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'}, 'language_info': {'name': 'python'}})
nbformat.validate(notebook)
nbformat.write(notebook, ROOT / 'MedWorkbench_Kaggle.ipynb')
print('Created', ROOT / 'MedWorkbench_Kaggle.ipynb')
