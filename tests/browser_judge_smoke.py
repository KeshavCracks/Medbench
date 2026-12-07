"""Browser acceptance test using a local deterministic model stub and actual PubMed.

Start the fake model on 9099 and GGUF-mode app on 8082 (see browser_agent_stub.py).
Set MW_PASSWORD; optional MW_TEST_AUDIO points to a public speech WAV for local
faster-whisper transcription. Never use private health data. This does not test
real model image understanding, generated-answer quality, or clinical accuracy.
"""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
password=os.environ.get('MW_PASSWORD')
if not password: raise SystemExit('Set the temporary local test MW_PASSWORD.')
root=Path(__file__).resolve().parents[1]
with sync_playwright() as p:
    b=p.chromium.launch(headless=True,args=['--no-sandbox']);page=b.new_page(viewport={'width':1440,'height':900});errors=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.goto('http://127.0.0.1:8082/',wait_until='networkidle');page.locator('#p').fill(password);page.get_by_role('button',name='Continue').click()
    expect(page.locator('#modelStatus')).to_contain_text('ready',timeout=15000)
    page.locator('#fileInput').set_input_files(str(root/'demo/fictional_study.pdf'));expect(page.locator('#fileCount')).to_have_text('1')
    page.locator('#researchToggle').click();page.locator('#query').fill('asthma self management randomized trial')
    page.locator('#prompt').fill('Read this fictional study and search the approved public query.');page.locator('#send').click()
    expect(page.locator('.agent-message')).to_contain_text('TEST STUB ONLY',timeout=60000)
    page.locator('#topEvidence').click();expect(page.locator('#evidenceStatus')).to_contain_text('1 of 1 selected document(s) read');expect(page.locator('#evidenceStatus')).to_contain_text('PubMed searched')
    expect(page.locator('.source-card').first).to_be_visible(timeout=10000);source_count=page.locator('.source-card').count()
    print('PASS: synthetic PDF document and real approved PubMed search; source cards:',source_count,'(fake model)')
    page.locator('#closePanel').click();page.locator('#newTask').click()
    page.locator('#fileInput').set_input_files(str(root/'demo/synthetic_red_square.png'));expect(page.locator('#fileCount')).to_have_text('1')
    page.locator('#prompt').fill('Describe this synthetic image.');page.locator('#send').click()
    expect(page.locator('.agent-message')).to_contain_text('image input received',timeout=30000)
    print('PASS: synthetic image routed to fake model; no model vision accuracy assessed')
    audio=os.environ.get('MW_TEST_AUDIO')
    if audio:
        page.locator('#newTask').click();page.locator('#fileInput').set_input_files(audio);expect(page.locator('#fileCount')).to_have_text('1')
        page.locator('#prompt').fill('Transcribe this public speech recording.');page.locator('#send').click()
        expect(page.locator('.agent-message')).to_contain_text('automatic transcript supplied',timeout=120000)
        transcript=page.locator('.transcript-box').inner_text().lower()
        assert 'country' in transcript and ('ask not' in transcript or 'ask what' in transcript),transcript
        print('PASS: public JFK speech → local faster-whisper → visible transcript → fake model')
    else:print('SKIP: audio; set MW_TEST_AUDIO to a public speech WAV')
    assert not errors,errors
    b.close()
