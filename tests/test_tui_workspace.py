"""Headless interactive UI + real local app; deterministic fake model only."""
import asyncio, importlib.util, json, os, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path
import pytest
import requests
pytest.importorskip('textual')
pytest.importorskip('mcp')
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tui_workspace import WorkbenchTUI, ApprovalScreen, HelpScreen
from textual.widgets import Input

def wait_health(url, process):
    for _ in range(200):
        if process.poll() is not None: raise RuntimeError('test service exited')
        try:
            urllib.request.urlopen(url,timeout=1); return
        except Exception: time.sleep(.1)
    raise TimeoutError('test service did not start')

def test_tui_fake_model_end_to_end():
    with tempfile.TemporaryDirectory(prefix='mw-tui-test-') as td:
        d=Path(td); marker=d/'marker'
        cfg={'servers':{'fixture':{'command':sys.executable,'args':[str(ROOT/'tests/mcp_fixture_server.py'),str(marker)],'allow_tools':['record']}}}
        model=subprocess.Popen([sys.executable,'-m','uvicorn','fake_model:app','--app-dir',str(ROOT/'tests'),'--host','127.0.0.1','--port','9396'],cwd=ROOT,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        service=None
        try:
            wait_health('http://127.0.0.1:9396/health',model)
            env={**os.environ,'MW_DEMO':'0','MW_PASSWORD':'terminal-test-password','MW_PROFILE':'gguf-e4b','MW_MODEL_URL':'http://127.0.0.1:9396','MW_DATA_DIR':str(d/'data'),'MW_MCP_CONFIG_JSON':json.dumps(cfg)}
            service=subprocess.Popen([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','8081','--no-access-log'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            wait_health('http://127.0.0.1:8081/health',service)
            session=requests.Session();session.trust_env=False
            session.post('http://127.0.0.1:8081/api/login',json={'password':'terminal-test-password'}).raise_for_status()
            for _ in range(150):
                if session.get('http://127.0.0.1:8081/api/status',timeout=2).json().get('status')=='ready':break
                time.sleep(.1)
            else:raise RuntimeError('fake model not ready')
            session.close()
            async def exercise():
                app=WorkbenchTUI('terminal-test-password',demo=True)
                async with app.run_test(size=(120,36)) as pilot:
                    async def until(predicate, seconds=12):
                        end=time.monotonic()+seconds
                        while time.monotonic()<end:
                            if predicate(): return
                            await pilot.pause(.1)
                        raise AssertionError('UI condition not reached')
                    await until(lambda: app.ready and not app.busy)
                    assert app.query_one('#side').display
                    await pilot.press('f1'); assert isinstance(app.screen, HelpScreen)
                    await pilot.press('escape'); assert not isinstance(app.screen, HelpScreen)
                    async def submit(value):
                        inp=app.query_one('#prompt',Input);inp.value=value;inp.focus();await pilot.press('enter');await pilot.pause(.1)
                    async def approval():
                        await until(lambda:isinstance(app.screen,ApprovalScreen))
                        await until(lambda: bool(app.screen.query('#approval-details')))
                        text=app.screen.details
                        return text
                    await submit('Create a workspace file with fictional data')
                    text=await approval();assert 'fictional-note.md' in text and '42 fictional participants.' in text
                    # Invalid confirmation cannot accidentally approve.
                    app.screen.query_one('#approval-input',Input).value='yes';await pilot.press('enter')
                    assert isinstance(app.screen,ApprovalScreen)
                    await pilot.press('escape'); await until(lambda:not app.busy)
                    artifact=d/'data/artifacts/fictional-note.md';assert not artifact.exists()
                    await submit('Create a workspace file with fictional data')
                    await approval();app.screen.query_one('#approval-input',Input).value='SESSION';await pilot.press('enter')
                    await until(lambda:not app.busy);assert artifact.read_text()=='42 fictional participants.' and app.terminal.session_writes
                    artifact.write_text('OLD CONTENT')
                    await submit('Create a workspace file with fictional data');await until(lambda:not app.busy)
                    assert artifact.read_text()=='42 fictional participants.' and not isinstance(app.screen,ApprovalScreen)
                    await submit('/revoke-approvals');await until(lambda:not app.busy);assert not app.terminal.session_writes
                    if os.environ.get('MW_TUI_SCREENSHOT_DIR'):
                        app.save_screenshot(str(Path(os.environ['MW_TUI_SCREENSHOT_DIR'])/'medworkbench-tui-preview.svg'))
                    await submit('/new');await until(lambda:not app.busy)
                    await submit('Invoke MCP fixture with fictional data')
                    text=await approval();assert 'fixture/record' in text and 'fictional marker' in text and 'not sandboxed' in text
                    await pilot.press('escape');await until(lambda:not app.busy);assert not marker.exists()
                    await submit('Invoke MCP fixture with fictional data')
                    await approval();app.screen.query_one('#approval-input',Input).value='APPROVE';await pilot.press('enter')
                    await until(lambda:not app.busy);assert marker.read_text()=='fictional marker'
                    await submit(':new');await until(lambda:not app.busy);assert len(app.terminal.chats)==3
                    await submit(':use 1');await until(lambda:not app.busy);assert len(app.terminal.chat['messages'])==6
                    sample=d/'fictional.txt';sample.write_text('Fictional: 42 participants.')
                    await submit('/attach '+str(sample));await until(lambda:not app.busy);assert len(app.terminal.chat['uploads'])==1
                    backup=d/'local-backup.zip'
                    await submit('/backup '+str(backup));await until(lambda:not app.busy);assert backup.exists()
                    await pilot.resize_terminal(70,28);await pilot.pause();assert not app.query_one('#side').display
                    await pilot.resize_terminal(120,36);await pilot.pause();assert app.query_one('#side').display
                    # Verify text entry history and restoration of draft.
                    inp=app.query_one('#prompt',Input);inp.value='draft';inp.focus();await pilot.press('up');assert inp.value=='/backup '+str(backup);await pilot.press('down');assert inp.value=='draft'
            asyncio.run(exercise())
        finally:
            for p in (service,model):
                if p:
                    p.terminate()
                    try:p.wait(timeout=10)
                    except subprocess.TimeoutExpired:p.kill();p.wait()


def test_approval_escapes_terminal_controls():
    screen=ApprovalScreen('file\x1b[31m\u202esecret', 'review')
    assert '\x1b' not in screen.details and '\u202e' not in screen.details
    assert r'\u001b' in screen.details and r'\u202e' in screen.details
