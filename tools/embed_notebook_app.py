"""Update the notebook's self-contained app bundle from the current project files."""
from pathlib import Path
import base64, hashlib, io, json, zipfile
root=Path(__file__).resolve().parents[1]
files=[root/'app.py',root/'agent.py',root/'workspace_tools.py',root/'workspace_backup.py',root/'notebook_ui.py',root/'model_bridge.py',root/'requirements.txt',*[p for p in (root/'static').iterdir() if p.is_file() and p.name!='medworkbench-logo.png']]
buf=io.BytesIO()
with zipfile.ZipFile(buf,'w',zipfile.ZIP_DEFLATED) as z:
    for p in sorted(files): z.writestr(str(p.relative_to(root)),p.read_bytes())
raw=buf.getvalue(); b64=base64.b64encode(raw).decode('ascii'); digest=hashlib.sha256(raw).hexdigest()
nbpath=root/'MedWorkbench_Colab.ipynb'; n=json.loads(nbpath.read_text())
n['cells'][0]['source']=[s+'\n' for s in """# Medbench · notebook research workspace

**Experimental prototype: public or fictional data only. Not for clinical decisions.** Model answers and citations can be wrong.

1. In Colab, select **Runtime → Change runtime type → T4 GPU**, subject to availability.
2. Run the setup cells, select a model and create a temporary workspace password.
3. Use the notebook task form to ask questions, upload public/fictional files and optionally approve a public PubMed query. The model runs on Colab's GPU, not on your computer.
4. Stop the session and delete the runtime when finished. Saved notebook outputs may be visible to anyone you share the notebook with.

**26B Q3** ran on one free T4 in a research pilot, but this updated notebook and 4K/8K contexts need a new Colab test. Startup and download can take minutes; 26B lacks direct audio and uses separate local CPU transcription. Free Colab restricts bypassing the notebook to interact primarily via a web UI; read the [Colab FAQ](https://research.google.com/colaboratory/faq.html). The optional tunnel is not a free-tier workaround. This prototype is not suitable for real patient data.""".splitlines()]
code=f'''# 2. Set up the included workspace — no separate upload required.
# This bundle is generated from the project source by tools/embed_notebook_app.py.
import base64, hashlib, io, os, zipfile
BUNDLE_SHA256 = '{digest}'
BUNDLE_B64 = (\n'''+''.join('    '+repr(b64[i:i+100])+'\n' for i in range(0,len(b64),100))+''')
bundle = base64.b64decode(BUNDLE_B64, validate=True)
if hashlib.sha256(bundle).hexdigest() != BUNDLE_SHA256:
    raise RuntimeError('Notebook workspace bundle is corrupted.')
root = '/content/medworkbench'
os.makedirs(root, exist_ok=True)
with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
    for member in archive.infolist():
        parts = member.filename.replace('\\\\', '/').split('/')
        if not parts or any(part in ('', '.', '..') for part in parts):
            raise ValueError('Unsafe bundled path')
        target = os.path.abspath(os.path.join(root, *parts))
        if os.path.commonpath([root, target]) != root:
            raise ValueError('Unsafe bundled path')
        if member.is_dir():
            os.makedirs(target, exist_ok=True)
        else:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with archive.open(member) as src, open(target, 'wb') as dst:
                import shutil
                shutil.copyfileobj(src, dst)
del bundle, BUNDLE_B64
print('Workspace is ready at', root)
'''
n['cells'][2]['source']=code.splitlines(keepends=True)
nbpath.write_text(json.dumps(n,indent=1,ensure_ascii=False)+'\n')
print(f'Embedded {len(files)} application files, {len(raw):,} bytes; SHA-256 {digest}')
