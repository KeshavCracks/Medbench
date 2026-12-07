"""Run a loopback-only web harness with an authenticated remote-model relay.

Experimental and for public/fictional data only. The remote gateway and tunnel
must already exist. No Kaggle session or tunnel is created by this launcher.
"""
import argparse
import getpass
import importlib.util
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import webbrowser
from pathlib import Path
import requests
from model_bridge import tunnel_origin,check_token

ROOT=Path(__file__).resolve().parent

def free(port):
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        s.bind(('127.0.0.1',port))

def stop(proc):
    if proc and proc.poll() is None:
        proc.terminate()
        try:proc.wait(timeout=8)
        except subprocess.TimeoutExpired:proc.kill();proc.wait()

def run(terminal=False,resume=False,mcp_config=None,plain=False):
    if terminal and not plain and importlib.util.find_spec('textual') is None:
        raise RuntimeError('Interactive terminal requires Textual: python -m pip install -r requirements-tui.txt (or use --terminal --plain).')
    print('Medbench experimental local workspace — PUBLIC/FICTIONAL DATA ONLY.')
    print('The gateway receives prompts, selected document text and model tool messages. Do not share the tunnel URL or key.')
    print('Start your remote gateway separately. Saved local files are unencrypted. No real health data.')
    if mcp_config:
        if importlib.util.find_spec('mcp') is None:raise RuntimeError('Install optional MCP support: python -m pip install -r requirements-mcp.txt')
        from mcp_tools import load_config
        from terminal_workspace import safe_terminal
        config=load_config(mcp_config)
        print('WARNING: MCP servers are local programs with your user account permissions; they are NOT sandboxed.')
        print('They start for discovery, before an individual tool call is approved. Use only programs you trust.')
        for name,s in config.items():
            print('  '+safe_terminal(name)+': '+safe_terminal(repr([s['command']]+s['args']))+'; allowed tools: '+safe_terminal(', '.join(s['allow_tools'])))
        if input('Type ENABLE to start these trusted local programs this session: ').strip()!='ENABLE':raise ValueError('MCP not enabled; no server was started.')
        mcp_config=json.dumps({'servers':config},ensure_ascii=False)
    remote=tunnel_origin(input('Cloudflare Quick Tunnel origin (HTTPS): ').strip())
    gateway_key=check_token(getpass.getpass('Remote gateway key (hidden): ').strip())
    password=getpass.getpass('Create a local workspace password (16+ characters, hidden): ')
    if len(password)<16:raise ValueError('Use at least 16 characters for the workspace password.')
    profile=input('Remote model profile [gguf-26b-q3]: ').strip() or 'gguf-26b-q3'
    if profile not in ('gguf-26b-q3','gguf-e4b'):raise ValueError('Choose gguf-26b-q3 or gguf-e4b.')
    data=Path.home()/'.medworkbench'/'data';data.mkdir(mode=0o700,parents=True,exist_ok=True)
    for port in (9098,8081):free(port)
    relay_key=secrets.token_urlsafe(32)
    env={**os.environ,'MW_BRIDGE_MODE':'relay','MW_RELAY_KEY':relay_key,'MW_GATEWAY_KEY':gateway_key,'MW_TUNNEL_URL':remote}
    relay=app=None
    try:
        relay=subprocess.Popen([sys.executable,'-m','uvicorn','model_bridge:build_from_env','--factory','--host','127.0.0.1','--port','9098','--no-access-log'],cwd=ROOT,env=env)
        env={**os.environ,'MW_PASSWORD':password,'MW_PROFILE':profile,'MW_MODEL_URL':'http://127.0.0.1:9098','MW_MODEL_KEY':relay_key,'MW_DATA_DIR':str(data),'MW_CONTEXT_TOKENS':'2048'}
        env.pop('MW_MCP_CONFIG',None);env.pop('MW_MCP_CONFIG_JSON',None)
        if mcp_config:env['MW_MCP_CONFIG_JSON']=mcp_config
        app=subprocess.Popen([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','8081','--no-access-log'],cwd=ROOT,env=env)
        del env, gateway_key
        http=requests.Session();http.trust_env=False
        for _ in range(60):
            if relay.poll() is not None or app.poll() is not None:raise RuntimeError('A workspace process exited; check errors above.')
            try:
                # Health checks only application startup, not model connectivity.
                if http.get('http://127.0.0.1:8081/health',timeout=2).ok:break
            except requests.RequestException:pass
            time.sleep(.5)
        else:raise RuntimeError('Local workspace did not start.')
        http.post('http://127.0.0.1:8081/api/login',json={'password':password},timeout=10).raise_for_status()
        print('Checking the remote model connection; this may take a minute…')
        deadline=time.monotonic()+150
        while time.monotonic()<deadline:
            if relay.poll() is not None or app.poll() is not None:raise RuntimeError('A workspace process exited during model startup.')
            status=http.get('http://127.0.0.1:8081/api/status',timeout=5).json()
            if status.get('status')=='ready':break
            if status.get('status')=='error':raise RuntimeError('Remote model is not ready; check the notebook and tunnel.')
            time.sleep(1)
        else:raise RuntimeError('Remote model did not become ready. Check the tunnel and retry.')
        http.close()
        print('Remote model connected. Local unencrypted data folder:',data)
        if terminal:
            print('Starting the terminal. The remote model may need a moment to become ready.')
            if plain:
                import terminal_workspace
                result=terminal_workspace.main(password=password,resume=resume)
            else:
                if importlib.util.find_spec('textual') is None:
                    raise RuntimeError('Interactive terminal requires Textual: python -m pip install -r requirements-tui.txt (or use --terminal --plain).')
                import tui_workspace
                result=tui_workspace.main(password=password,resume=resume)
            del password
            if result not in (None,0):raise RuntimeError('Terminal workspace could not start.')
        else:
            del password
            print('Local interface: http://127.0.0.1:8081 — sign in with the local password.')
            print('Model status may take a moment; Ctrl+C stops the local app and relay, not the Kaggle session.')
            webbrowser.open('http://127.0.0.1:8081')
            while relay.poll() is None and app.poll() is None:time.sleep(1)
            raise RuntimeError('A workspace process exited; remote Kaggle session may still be running.')
    except KeyboardInterrupt:print('\nStopping local workspace. Stop the Kaggle session separately.')
    finally:stop(app);stop(relay)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description='Start the experimental local Medbench workspace.')
    parser.add_argument('--terminal',action='store_true',help='Open the terminal interface instead of the browser')
    parser.add_argument('--resume',action='store_true',help='Resume the last saved chat (with --terminal)')
    parser.add_argument('--plain',action='store_true',help='Use the accessible plain-text terminal (with --terminal)')
    parser.add_argument('--mcp-config',help='Explicitly enable trusted local MCP servers from a JSON config')
    args=parser.parse_args()
    if args.resume and not args.terminal:parser.error('--resume requires --terminal')
    if args.plain and not args.terminal:parser.error('--plain requires --terminal')
    try:run(terminal=args.terminal,resume=args.resume,mcp_config=args.mcp_config,plain=args.plain)
    except Exception as exc:print('Could not start:',str(exc),file=sys.stderr);sys.exit(1)
