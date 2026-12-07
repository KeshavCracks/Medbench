"""Portable, unencrypted workspace backup for synthetic/public data only."""
import io, json, os, re, stat, zipfile
from pathlib import Path
from workspace_tools import ArtifactStore, MAX_SIZE
ID=re.compile(r'[0-9a-f]{32}\Z')
UPLOAD=re.compile(r'[0-9a-f]{32}\.(?:pdf|txt|md|png|jpg|jpeg|wav|mp3|m4a|ogg|webm|converted\.wav)\Z')
MAX_TOTAL=50*1024*1024
MAX_FILES=250

def make_backup(data, files, artifacts, chats):
    data=Path(data).resolve();entries={'chats.json':json.dumps(chats,ensure_ascii=False).encode()}
    for fid,item in files.items():
        if not ID.fullmatch(fid):raise ValueError('Invalid upload metadata')
        x=dict(item);p=Path(x['path']).resolve()
        if p.parent!=data or not UPLOAD.fullmatch(p.name) or not p.name.startswith(fid+'.'):raise ValueError('Unsafe upload metadata')
        x['path']=p.name;entries['metadata/'+fid+'.json']=json.dumps(x,ensure_ascii=False).encode()
        for f in data.glob(fid+'.*'):
            if UPLOAD.fullmatch(f.name) and f.is_file() and not f.is_symlink():
                if f.stat().st_size>15*1024*1024 or sum(map(len,entries.values()))+f.stat().st_size>MAX_TOTAL:raise ValueError('Workspace exceeds backup size limit.')
                entries['uploads/'+f.name]=f.read_bytes()
        if 'uploads/'+p.name not in entries:raise ValueError('Upload missing from runtime')
    for f in artifacts.list():entries['artifacts/'+f['name']]=artifacts.read(f['name']).encode('utf-8')
    if len(entries)>MAX_FILES or sum(map(len,entries.values()))>MAX_TOTAL:raise ValueError('Workspace exceeds backup limits (50 MB or 250 files).')
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for n,b in entries.items():z.writestr(n,b)
    return out.getvalue()

def parse_backup(blob):
    if len(blob)>MAX_TOTAL:raise ValueError('Backup exceeds 50 MB.')
    try:
        z=zipfile.ZipFile(io.BytesIO(blob));infos=z.infolist()
        if len(infos)>MAX_FILES or sum(i.file_size for i in infos)>MAX_TOTAL:raise ValueError('Backup exceeds extraction limits.')
        names=[i.filename for i in infos]
        if len(set(names))!=len(names):raise ValueError('Duplicate backup entries.')
        parts={}
        for i in infos:
            n=i.filename;mode=(i.external_attr >> 16)
            if i.is_dir() or (stat.S_IFMT(mode) and not stat.S_ISREG(mode)):raise ValueError('Unsupported backup entry.')
            if n=='chats.json':pass
            elif n.startswith('metadata/') and ID.fullmatch(n[9:-5] if n.endswith('.json') else ''):pass
            elif n.startswith('uploads/') and UPLOAD.fullmatch(n[8:]):
                if i.file_size>15*1024*1024:raise ValueError('Attachment too large.')
            elif n.startswith('artifacts/'):
                ArtifactStore.check_name(n[10:])
                if i.file_size>MAX_SIZE:raise ValueError('Artifact too large.')
            else:raise ValueError('Unexpected backup entry.')
            parts[n]=z.read(i)
    except (zipfile.BadZipFile,RuntimeError,OSError) as exc:raise ValueError('Invalid backup archive.') from exc
    try:
        chats=json.loads(parts['chats.json'])
        if not isinstance(chats,list) or len(chats)>100 or len(parts['chats.json'])>2_000_000:raise ValueError('Invalid chat backup')
        for c in chats:
            if not isinstance(c,dict) or not isinstance(c.get('id'),str) or not isinstance(c.get('messages'),list) or not isinstance(c.get('uploads',[]),list):raise ValueError('Invalid chat record')
        metadata={}
        for n,b in parts.items():
            if not n.startswith('metadata/'):continue
            fid=n[9:-5];item=json.loads(b)
            if not isinstance(item,dict):raise ValueError('Invalid attachment metadata')
            name=item.get('path')
            if not isinstance(item,dict) or item.get('id')!=fid or not isinstance(name,str) or not UPLOAD.fullmatch(name) or not name.startswith(fid+'.') or 'uploads/'+name not in parts:raise ValueError('Invalid attachment metadata')
            if item.get('kind') not in ('document','image','audio') or not isinstance(item.get('name'),str) or len(item['name'])>100 or not isinstance(item.get('text',''),str) or len(item.get('text',''))>25000:raise ValueError('Invalid attachment data')
            metadata[fid]=item
        for n in parts:
            if n.startswith('uploads/') and n[8:40] not in metadata:raise ValueError('Orphaned attachment')
        for n,b in parts.items():
            if n.startswith('artifacts/'):b.decode('utf-8')
    except (KeyError,TypeError,UnicodeError,json.JSONDecodeError) as exc:raise ValueError('Invalid backup data.') from exc
    return chats,metadata,parts
