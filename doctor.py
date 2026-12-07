"""Local diagnostics; never submits prompts, starts servers, or retries a model job."""
import argparse,getpass,importlib.util,socket,sys,time
from pathlib import Path

DEPENDENCIES=(('fastapi','fastapi'),('uvicorn','uvicorn'),('requests','requests'),('multipart','python-multipart'),('pypdf','pypdf'),('PIL','Pillow'),('huggingface_hub','huggingface_hub'))

def inspect_local():
    issues=[]
    print('Python:',sys.version.split()[0], '(3.11+ required)')
    if sys.version_info<(3,11):issues.append('Python 3.11 or newer required')
    for module,label in DEPENDENCIES:
        ok=importlib.util.find_spec(module) is not None
        print(('OK     ' if ok else 'MISSING')+' '+label)
        if not ok:issues.append(label)
    for port in (8081,9098):
        try:
            with socket.socket() as sock:
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);sock.bind(('127.0.0.1',port))
            print('OK      Local port',port,'available')
        except OSError:
            print('IN USE  Local port',port,'— stop the other process before launching')
            issues.append('port '+str(port))
    print('MCP support:', 'installed (still disabled unless explicitly enabled)' if importlib.util.find_spec('mcp') else 'not installed (optional)')
    print('Storage:',Path.home()/'.medworkbench'/'data','(unencrypted; fictional/public data only)')
    if issues:print('Fix the issues above. Install dependencies with: python -m pip install -r requirements.txt')
    else:print('Local checks passed. No model request was sent.')
    return not issues

def check_remote(url,key,seconds=60,session=None,wait=time.sleep,clock=time.monotonic):
    import requests
    from model_bridge import tunnel_origin,check_token
    base=tunnel_origin(url);key=check_token(key)
    http=session or requests.Session();http.trust_env=False
    end=clock()+seconds
    try:
        while True:
            try:
                r=http.get(base+'/health',headers={'Authorization':'Bearer '+key},allow_redirects=False,timeout=(5,8))
                if r.status_code==200:
                    print('Remote gateway answered successfully. This does not submit a model request or prove inference works.')
                    return True
                if r.status_code in (401,403):
                    print('Gateway rejected the key. Check the hidden key and restart the notebook gateway if needed.')
                    return False
                if r.status_code not in (429,500,502,503,504):
                    print('Gateway returned HTTP',r.status_code,'— verify the notebook and private tunnel origin.')
                    return False
            except requests.exceptions.SSLError:
                print('TLS verification failed. Do not bypass certificate checks.');return False
            except requests.RequestException:pass
            if clock()>=end:
                print('Gateway did not become reachable in time. Confirm Kaggle session, tunnel and internet; DNS can take time.')
                return False
            wait(3)
    finally:
        if session is None:http.close()

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Diagnose local setup; optionally check an already-running remote gateway.')
    parser.add_argument('--remote',action='store_true',help='Check remote gateway health using hidden key (does not start Kaggle)')
    args=parser.parse_args();ok=inspect_local()
    if args.remote:
        try:
            origin=input('Private Cloudflare Quick Tunnel HTTPS origin: ').strip()
            key=getpass.getpass('Remote gateway key (hidden): ').strip()
            ok=check_remote(origin,key) and ok
        except (ValueError,ImportError):print('Invalid origin/key or missing dependencies.');ok=False
    sys.exit(0 if ok else 1)
