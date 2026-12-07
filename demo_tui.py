"""Local-only TUI preview with a deterministic fake model and disposable data.

Not for real patient or sensitive data. No Kaggle, tunnel or GPU is involved.
"""
import importlib.util
import os
import secrets
import subprocess
import sys
import tempfile
import time
from pathlib import Path
import requests
from local_workspace import free, stop

ROOT=Path(__file__).resolve().parent

def wait(url, proc, seconds=30):
    client=requests.Session();client.trust_env=False
    try:
        deadline=time.monotonic()+seconds
        while time.monotonic()<deadline:
            if proc.poll() is not None:raise RuntimeError('A demo service exited. Check whether the ports are available.')
            try:
                if client.get(url,timeout=1).status_code==200:return
            except requests.RequestException:pass
            time.sleep(.2)
        raise RuntimeError('Demo service did not start.')
    finally:client.close()

def main():
    if importlib.util.find_spec('textual') is None:
        print('Install the interactive terminal dependencies first: python -m pip install -r requirements-tui.txt',file=sys.stderr);return 1
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        print('The demo requires an interactive terminal.',file=sys.stderr);return 1
    for port in (8081,9396):free(port)
    print('DEMO ONLY: deterministic fake model, not MedGemma. No real or sensitive data. Demo workspace is discarded on exit; manual backups remain.')
    base_env={k:v for k,v in os.environ.items() if not k.startswith('MW_')}
    password=secrets.token_urlsafe(24); model=service=None
    with tempfile.TemporaryDirectory(prefix='medworkbench-demo-') as tmp:
        try:
            model=subprocess.Popen([sys.executable,'-m','uvicorn','fake_model:app','--app-dir',str(ROOT/'tests'),'--host','127.0.0.1','--port','9396','--no-access-log'],cwd=ROOT,env=base_env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            wait('http://127.0.0.1:9396/health',model)
            env={**base_env,'MW_DEMO':'0','MW_PASSWORD':password,'MW_PROFILE':'gguf-e4b','MW_MODEL_URL':'http://127.0.0.1:9396','MW_DATA_DIR':str(Path(tmp)/'data')}
            service=subprocess.Popen([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','8081','--no-access-log'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            wait('http://127.0.0.1:8081/health',service)
            s=requests.Session();s.trust_env=False
            try:
                s.post('http://127.0.0.1:8081/api/login',json={'password':password},timeout=5).raise_for_status()
                deadline=time.monotonic()+30
                while time.monotonic()<deadline:
                    if s.get('http://127.0.0.1:8081/api/status',timeout=2).json().get('status')=='ready':break
                    time.sleep(.2)
                else:raise RuntimeError('Demo model did not become ready.')
            finally:s.close()
            import tui_workspace
            return tui_workspace.main(password=password,demo=True)
        finally:stop(service);stop(model)

if __name__=='__main__':
    try:sys.exit(main())
    except (OSError,RuntimeError,requests.RequestException) as exc:
        print('Could not start demo:',str(exc)[:200],file=sys.stderr);sys.exit(1)
