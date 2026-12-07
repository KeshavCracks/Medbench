"""Browser evidence-panel test using synthetic data and a local deterministic model.

Start tests/fake_model.py on 127.0.0.1:9099, then the app on 127.0.0.1:8082
with MW_PROFILE=gguf-e4b, MW_MODEL_URL=http://127.0.0.1:9099 and MW_PASSWORD
set to an ephemeral test-only password. Run this script with the same MW_PASSWORD.
Never use a real model or health data for this stub test.
"""
import os
from playwright.sync_api import sync_playwright,expect
password=os.environ.get('MW_PASSWORD')
if not password: raise SystemExit('Set MW_PASSWORD to your temporary local test password.')
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,args=['--no-sandbox']);page=b.new_page();errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://127.0.0.1:8082/',wait_until='networkidle')
    page.locator('#p').fill(password);page.get_by_role('button',name='Continue').click()
    expect(page.locator('#modelStatus')).to_contain_text('ready',timeout=15000)
    page.locator('#fileInput').set_input_files({'name':'synthetic-long.txt','mimeType':'text/plain','buffer':b'A synthetic sentence. '*400})
    expect(page.locator('#fileCount')).to_have_text('1')
    page.locator('#prompt').fill('Review this synthetic document.');page.locator('#send').click()
    expect(page.locator('.agent-message')).to_contain_text('TEST STUB ONLY',timeout=30000)
    expect(page.locator('.agent-message')).to_contain_text('excerpt(s)')
    page.locator('#topEvidence').click()
    expect(page.locator('#evidenceStatus')).to_contain_text('1 of 1 selected document(s) read')
    expect(page.locator('#evidenceStatus')).to_contain_text('PubMed not searched')
    expect(page.locator('#docExcerpts')).to_contain_text('synthetic-long.txt')
    page.locator('#docExcerpts summary').click()
    expect(page.locator('#docExcerpts')).to_contain_text('A synthetic sentence.')
    assert not errors,errors
    b.close()
print('PASS: stub browser evidence and document-excerpt review')
