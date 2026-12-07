"""Local synthetic-only demo test; starts and stops its own app twice."""
import os, subprocess, sys, tempfile, time, urllib.request
from playwright.sync_api import sync_playwright, expect

url='http://127.0.0.1:8095'
def start(data):
    env={**os.environ,'MW_DEMO':'1','MW_DATA_DIR':data}
    p=subprocess.Popen([sys.executable,'-m','uvicorn','app:app','--host','127.0.0.1','--port','8095'],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(100):
        if p.poll() is not None: raise RuntimeError('Server exited')
        try:
            urllib.request.urlopen(url+'/health',timeout=1).read();return p
        except Exception:time.sleep(.1)
    raise RuntimeError('Server did not start')
def stop(p):
    p.terminate();p.wait(timeout=10)
with tempfile.TemporaryDirectory(prefix='mw-persistence-test-') as data:
    proc=start(data)
    try:
      with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True,args=['--no-sandbox']);page=browser.new_page();errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.goto(url,wait_until='networkidle');expect(page.locator('#modelStatus')).to_contain_text('Demo')
        page.locator('#fileInput').set_input_files({'name':'synthetic.txt','mimeType':'text/plain','buffer':b'42 imaginary participants'})
        expect(page.locator('#fileCount')).to_have_text('1')
        page.locator('#prompt').fill('My fictional study question');page.locator('#send').click()
        expect(page.locator('.agent-message')).to_contain_text('Demo mode',timeout=15000)
        page.wait_for_timeout(1000)
        page.reload(wait_until='networkidle')
        expect(page.locator('.user-message')).to_contain_text('My fictional study question')
        expect(page.locator('#fileCount')).to_have_text('1')
        stop(proc);proc=start(data)
        page.reload(wait_until='networkidle')
        expect(page.locator('.user-message')).to_contain_text('My fictional study question')
        expect(page.locator('#fileCount')).to_have_text('1')
        page.locator('#prompt').fill('Use the restored synthetic attachment');page.locator('#send').click()
        expect(page.locator('.agent-message').last).to_contain_text('Demo mode',timeout=15000)
        page.on('dialog',lambda d:d.accept());page.locator('#clearWorkspace').click()
        expect(page.locator('#welcome')).to_be_visible();page.wait_for_timeout(800)
        page.reload(wait_until='networkidle');expect(page.locator('.user-message')).to_have_count(0);expect(page.locator('#fileCount')).to_have_text('0')
        assert not errors,errors
        browser.close()
        print('PASS: saved chat and attachment survive refresh and app restart, attachment reusable; clear survives refresh (local demo).')
    finally:stop(proc)
