"""Confined, approval-gated text artifact operations; no shell or network access."""
import hashlib, os, re, stat, threading
from pathlib import Path

NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9 _.-]{0,79}\.(?:txt|md|csv|json)\Z',re.I)
MAX_SIZE = 6000
class ArtifactStore:
    def __init__(self,root):
        self.root=Path(root);self.root.mkdir(mode=0o700,parents=True,exist_ok=True)
        if self.root.is_symlink():raise ValueError('Artifact directory may not be a symlink')
        self.lock=threading.Lock()
    @staticmethod
    def check_name(name):
        if not isinstance(name,str) or not NAME.fullmatch(name) or '..' in name:
            raise ValueError('Use a simple filename ending in .txt, .md, .csv, or .json; paths are not allowed.')
        return name
    def _read(self,name):
        name=self.check_name(name);fd_dir=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd_dir)
            try:
                st=os.fstat(fd)
                if not stat.S_ISREG(st.st_mode) or st.st_size>MAX_SIZE:raise ValueError('File is not a supported small text file.')
                with os.fdopen(fd,'rb',closefd=False) as f:data=f.read(MAX_SIZE+1)
                if len(data)>MAX_SIZE:raise ValueError('File is too large.')
                return data.decode('utf-8')
            finally:os.close(fd)
        finally:os.close(fd_dir)
    def list(self):
        with self.lock:
            output=[]
            for p in sorted(self.root.iterdir(),key=lambda p:p.name.lower()):
                if len(output)>=100:break
                try:
                    self.check_name(p.name);st=p.lstat()
                    if stat.S_ISREG(st.st_mode) and st.st_size<=MAX_SIZE:output.append({'name':p.name,'size':st.st_size})
                except (ValueError,OSError):continue
            return output
    def read(self,name):
        with self.lock:return self._read(name)
    def write(self,name,content,approve):
        name=self.check_name(name)
        if not isinstance(content,str) or len(content.encode('utf-8'))>MAX_SIZE:raise ValueError('Artifact content is too large.')
        with self.lock:
            try:before=self._read(name);existing=True
            except FileNotFoundError:before='';existing=False
            fingerprint=hashlib.sha256(before.encode()).hexdigest() if existing else None
        # No filesystem lock while waiting on the user; compare the old content afterward.
        if not approve({'kind':'write_artifact','name':name,'content':content,'previous_content':before,'overwrite':existing}):return {'status':'rejected','name':name}
        with self.lock:
            try:current=self._read(name);current_hash=hashlib.sha256(current.encode()).hexdigest()
            except FileNotFoundError:current_hash=None
            if current_hash!=fingerprint:raise ValueError('File changed while awaiting approval; request a new approval.')
            fd_dir=os.open(self.root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
            tmp='.tmp-'+os.urandom(12).hex()
            try:
                fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600,dir_fd=fd_dir)
                try:
                    with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(content)
                except BaseException:
                    try:os.unlink(tmp,dir_fd=fd_dir)
                    except FileNotFoundError:pass
                    raise
                os.replace(tmp,name,src_dir_fd=fd_dir,dst_dir_fd=fd_dir)
            finally:
                try:os.unlink(tmp,dir_fd=fd_dir)
                except FileNotFoundError:pass
                os.close(fd_dir)
        return {'status':'written','name':name,'bytes':len(content.encode('utf-8'))}
